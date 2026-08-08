"""企业级 Agent Workflow Engine：DAG 工作流编排系统。

Phase 10-18 v2:
    - WorkflowEngine 类式引擎
    - 支持节点类型: planner / tool / rag / llm / reflection
    - 每个节点自动生成 AgentTrace step
    - 失败重试 + 节点间结果传递
    - 保持与 agent_loop / agent_plan_loop / agent_reflection_loop 完全兼容

用法:
    from app.services.workflow_engine import WorkflowEngine
    engine = WorkflowEngine()
    result = engine.run(workflow_id=1, input_data={"query": "..."}, user_id=1)
"""

import json
import time
import traceback
from datetime import datetime

import requests

from app.core.config import settings
from app.core.logger import get_logger
from app.db.database import SessionLocal
from app.db.models import Workflow, WorkflowNode, WorkflowExecution

logger = get_logger(__name__)

# ============================================================
# 单例
# ============================================================
workflow_engine = None  # 延迟初始化


def get_workflow_engine():
    """获取 WorkflowEngine 单例。"""
    global workflow_engine
    if workflow_engine is None:
        workflow_engine = WorkflowEngine()
    return workflow_engine


# ============================================================
# WorkflowEngine
# ============================================================
class WorkflowEngine:
    """企业级 Workflow 执行引擎。

    支持节点类型:
        planner    — plan_task(query)
        tool       — tool_manager.execute(name, **args)
        rag        — build_context(user_id, query)
        llm        — DeepSeek LLM 直接调用
        reflection — reflect_answer(query, answer, tool_results, context)
    """

    VALID_NODE_TYPES = {"planner", "tool", "rag", "llm", "reflection"}

    # ============================================================
    # 创建工作流
    # ============================================================
    def create_workflow(
        self,
        name: str,
        nodes: list[dict],
        user_id: int | None = None,
        description: str = "",
        status: str = "active",
    ) -> dict | None:
        """创建基于节点的 Workflow。

        Args:
            name:        工作流名称
            nodes:       节点列表 [{node_type, node_name, config?, order?}]
            user_id:     创建者 ID
            description: 描述
            status:      active / draft / archived

        Returns:
            {id, name, nodes: [{id, node_type, node_name, config, order}]}
        """
        for node in nodes:
            if node.get("node_type") not in self.VALID_NODE_TYPES:
                logger.warning("[workflow_engine] invalid node_type: %s", node.get("node_type"))
                return None

        db = SessionLocal()
        try:
            wf = Workflow(
                name=name,
                description=description,
                user_id=user_id,
                status=status,
                enabled=(status == "active"),
            )
            db.add(wf)
            db.flush()

            created_nodes = []
            for i, node_data in enumerate(nodes):
                node_order = node_data.get("order", i)
                node = WorkflowNode(
                    workflow_id=wf.id,
                    node_type=node_data["node_type"],
                    node_name=node_data.get("node_name", f"{node_data['node_type']}-{i}"),
                    config=node_data.get("config"),
                    config_json=node_data.get("config"),  # 同步旧字段
                    order=node_order,
                    order_index=node_order,  # 同步旧字段
                )
                db.add(node)
                db.flush()
                created_nodes.append({
                    "id": node.id,
                    "node_type": node.node_type,
                    "node_name": node.node_name,
                    "config": node.config,
                    "order": node.order,
                })

            db.commit()
            logger.info("[workflow_engine] created: name=%s nodes=%d user=%s",
                        name, len(created_nodes), user_id)
            return {
                "id": wf.id,
                "name": wf.name,
                "description": wf.description,
                "user_id": wf.user_id,
                "status": wf.status,
                "nodes": created_nodes,
                "created_at": wf.created_at.isoformat() if wf.created_at else None,
            }
        except Exception as e:
            logger.error("[workflow_engine] create failed: %s", e)
            db.rollback()
            return None
        finally:
            db.close()

    # ============================================================
    # 查询工作流
    # ============================================================
    def list_workflows(self, user_id: int | None = None) -> list[dict]:
        """列出工作流，可选按用户过滤。"""
        db = SessionLocal()
        try:
            q = db.query(Workflow).order_by(Workflow.created_at.desc())
            if user_id is not None:
                q = q.filter(Workflow.user_id == user_id)
            workflows = q.all()
            return [
                {
                    "id": w.id,
                    "name": w.name,
                    "description": w.description,
                    "user_id": w.user_id,
                    "status": w.status,
                    "nodes_count": len(w.nodes) if w.nodes else 0,
                    "created_at": w.created_at.isoformat() if w.created_at else None,
                }
                for w in workflows
            ]
        finally:
            db.close()

    def get_workflow(self, workflow_id: int) -> dict | None:
        """获取工作流详情（含节点列表）。"""
        db = SessionLocal()
        try:
            wf = db.query(Workflow).filter(Workflow.id == workflow_id).first()
            if not wf:
                return None
            nodes = (db.query(WorkflowNode)
                     .filter(WorkflowNode.workflow_id == workflow_id)
                     .order_by(WorkflowNode.order)
                     .all())
            return {
                "id": wf.id,
                "name": wf.name,
                "description": wf.description,
                "user_id": wf.user_id,
                "status": wf.status,
                "created_at": wf.created_at.isoformat() if wf.created_at else None,
                "nodes": [
                    {
                        "id": n.id,
                        "node_type": n.node_type,
                        "node_name": n.node_name,
                        "config": n.config or n.config_json,
                        "order": n.order,
                    }
                    for n in nodes
                ],
            }
        finally:
            db.close()

    # ============================================================
    # 执行引擎核心
    # ============================================================
    def run(
        self,
        workflow_id: int,
        input_data: dict | None = None,
        user_id: int | None = None,
    ) -> dict | None:
        """执行工作流。

        流程:
            1. 加载 workflow + nodes
            2. 创建 AgentTrace
            3. 创建 WorkflowExecution (status=running, started_at=now)
            4. 顺序执行每个 node: 失败重试 → 结果传递
            5. 完成 execution (status, finished_at)
            6. 完成 trace

        Args:
            workflow_id: 工作流 ID
            input_data:  输入数据 {"query": "..."}
            user_id:     执行用户 ID

        Returns:
            {execution_id, workflow_id, status, final_output,
             node_results: [...], trace_id, started_at, finished_at}
        """
        input_data = input_data or {}
        query = input_data.get("query", "")

        # 1. 加载
        wf_dict = self.get_workflow(workflow_id)
        if not wf_dict:
            logger.warning("[workflow_engine] not found: id=%d", workflow_id)
            return None

        nodes = wf_dict.get("nodes", [])
        if not nodes:
            logger.warning("[workflow_engine] no nodes in workflow: id=%d", workflow_id)
            return None

        logger.info("[workflow_engine] running: name=%s nodes=%d user=%s",
                    wf_dict["name"], len(nodes), user_id)

        # 2. 创建 Trace
        trace_id = self._create_trace(user_id, query, wf_dict["name"])

        # 3. 创建 Execution
        started_at = datetime.now()
        execution_id = self._create_execution(workflow_id, user_id, trace_id, query, started_at)

        # 4. 顺序执行节点
        context = {}
        node_results = []
        completed = 0
        failed = 0
        total_tokens = 0
        final_output = ""
        workflow_status = "completed"

        for idx, node in enumerate(nodes):
            node_type = node["node_type"]
            node_name = node["node_name"]
            config = node.get("config") or {}
            max_retries = config.get("max_retries", 0)

            logger.info("[workflow_engine] node %d/%d: type=%s name=%s",
                        idx + 1, len(nodes), node_type, node_name)

            # 失败重试循环
            nr = None
            for attempt in range(max_retries + 1):
                nr = self._execute_single_node(
                    node_type, config, query, user_id, context,
                    node_name, trace_id, attempt,
                )
                if nr["success"]:
                    break
                if attempt < max_retries:
                    logger.info("[workflow_engine] retry %d/%d for node %s",
                                attempt + 1, max_retries, node_name)
                    time.sleep(0.5)  # 短暂等待后再重试

            nr["node_id"] = node["id"]
            nr["node_order"] = idx + 1
            node_results.append(nr)

            if nr["success"]:
                completed += 1
                total_tokens += nr.get("tokens", 0)
                context[node_name] = {
                    "output": nr["output"],
                    "data": nr.get("data", {}),
                }
                final_output = nr["output"]
            else:
                failed += 1
                if config.get("stop_on_failure"):
                    workflow_status = "failed"
                    break

        finished_at = datetime.now()

        # 5. 完成 execution
        if failed > 0 and workflow_status != "failed":
            workflow_status = "partial"

        self._finish_execution(execution_id, workflow_status, final_output,
                               node_results, total_tokens, finished_at)

        # 6. 完成 trace
        self._finish_trace(trace_id, total_tokens,
                           "success" if workflow_status == "completed" else workflow_status)

        total_duration_ms = int((finished_at - started_at).total_seconds() * 1000)

        report = {
            "execution_id": execution_id,
            "workflow_id": workflow_id,
            "workflow_name": wf_dict["name"],
            "status": workflow_status,
            "final_output": final_output,
            "node_results": node_results,
            "total_duration_ms": total_duration_ms,
            "total_tokens": total_tokens,
            "trace_id": trace_id,
            "started_at": started_at.isoformat() if started_at else None,
            "finished_at": finished_at.isoformat() if finished_at else None,
        }

        logger.info("[workflow_engine] done: status=%s nodes=%d/%d duration=%dms",
                    workflow_status, completed, len(nodes), total_duration_ms)
        return report

    # ============================================================
    # 节点执行
    # ============================================================
    def _execute_single_node(
        self, node_type: str, config: dict, query: str, user_id: int | None,
        context: dict, node_name: str, trace_id: int, attempt: int,
    ) -> dict:
        """执行单个节点并记录 trace step。"""
        t0 = time.time()

        try:
            if node_type == "planner":
                result = self._execute_planner(config, query, context)
            elif node_type == "tool":
                result = self._execute_tool(config, context)
            elif node_type == "rag":
                result = self._execute_rag(config, query, user_id, context)
            elif node_type == "llm":
                result = self._execute_llm(config, query, context)
            elif node_type == "reflection":
                result = self._execute_reflection(config, query, context)
            else:
                result = {"success": False, "output": f"未知节点类型: {node_type}",
                          "data": {}, "tokens": 0, "error": f"unknown type: {node_type}"}
        except Exception as e:
            logger.error("[workflow_engine] node '%s' exception: %s", node_name, e)
            result = {"success": False, "output": f"执行异常: {e}",
                      "data": {}, "tokens": 0, "error": f"{type(e).__name__}: {e}"}

        duration_ms = int((time.time() - t0) * 1000)
        result["duration_ms"] = duration_ms

        # 记录 trace step
        step_name = f"{node_name}" + (f" (retry {attempt})" if attempt > 0 else "")
        self._add_trace_step(trace_id, node_type, step_name,
                             input_data={"query": query[:200] if query else "",
                                         "config": {k: v for k, v in config.items()
                                                    if k not in ("prompt",)}},
                             output_data={"success": result["success"],
                                          "output_len": len(result.get("output", "")),
                                          "error": result.get("error")},
                             duration_ms=duration_ms)
        return result

    # ============================================================
    # 节点处理器
    # ============================================================
    def _execute_planner(self, config: dict, query: str, context: dict) -> dict:
        """Planner 节点：调用 plan_task 生成任务计划。"""
        try:
            from app.services.planner_service import plan_task
            ctx_summary = self._summarize_context(context)
            plan_query = f"{ctx_summary}\n\n{query}"
            plan = plan_task(plan_query)

            if not plan:
                output = "（无需规划——简单问题或解析失败）"
            else:
                lines = [f"- Step {s['step']}: {s['action']}({json.dumps(s.get('args', {}), ensure_ascii=False)})"
                         for s in plan]
                output = "## 任务计划\n" + "\n".join(lines)

            return {"success": True, "output": output,
                    "data": {"plan": plan, "steps": len(plan)},
                    "tokens": 0, "error": None}
        except Exception as e:
            return {"success": False, "output": f"[planner] 失败: {e}",
                    "data": {}, "tokens": 0, "error": str(e)}

    def _execute_tool(self, config: dict, context: dict) -> dict:
        """Tool 节点：调用 ToolManager。"""
        tool_name = config.get("tool_name", "")
        tool_args = dict(config.get("tool_args", {}) or {})

        if not tool_name:
            return {"success": False, "output": "tool 节点缺少 tool_name",
                    "data": {}, "tokens": 0, "error": "missing tool_name"}

        # 解析 $key 占位符
        for key, value in tool_args.items():
            if isinstance(value, str) and value.startswith("$"):
                ctx_key = value[1:]
                if ctx_key in context:
                    tool_args[key] = context[ctx_key].get("output", value)

        try:
            from app.services.tools import tool_manager
            result = tool_manager.execute(tool_name, **tool_args)

            if isinstance(result, dict) and "error" in result:
                err_msg = result["error"]
                return {"success": False,
                        "output": f"[tool:{tool_name}] {err_msg}",
                        "data": {"tool_name": tool_name, "result": result},
                        "tokens": 0, "error": err_msg}

            output = json.dumps(result, ensure_ascii=False)
            if len(output) > 2000:
                output = output[:2000] + "..."
            return {"success": True, "output": output,
                    "data": {"tool_name": tool_name, "result": result},
                    "tokens": 0, "error": None}
        except Exception as e:
            return {"success": False, "output": f"[tool:{tool_name}] 异常: {e}",
                    "data": {}, "tokens": 0, "error": str(e)}

    def _execute_rag(self, config: dict, query: str,
                     user_id: int | None, context: dict) -> dict:
        """RAG 节点：调用 build_context。"""
        search_query = config.get("search_query", query or "")
        try:
            from app.services.rag_service import build_context
            rag = build_context(user_id=user_id or 0, query=search_query)

            memory_items = rag.get("memory_context", [])
            knowledge_items = rag.get("knowledge_context", [])

            parts = []
            if memory_items:
                parts.append("## 用户长期记忆\n" + "\n".join(f"- {m}" for m in memory_items))
            if knowledge_items:
                parts.append("## 知识库参考\n" + "\n".join(
                    f"- [{c['score']:.2f}] {c['content']}" for c in knowledge_items
                ))

            output = "\n\n".join(parts) if parts else "（未找到相关上下文）"
            return {"success": True, "output": output,
                    "data": {"memory_count": len(memory_items),
                             "knowledge_count": len(knowledge_items)},
                    "tokens": 0, "error": None}
        except Exception as e:
            return {"success": False, "output": f"[rag] 失败: {e}",
                    "data": {}, "tokens": 0, "error": str(e)}

    def _execute_llm(self, config: dict, query: str, context: dict) -> dict:
        """LLM 节点：调用 DeepSeek 直接生成。"""
        system_prompt = config.get("prompt", "你是一个专业的金融分析助手。")
        ctx_summary = self._summarize_context(context)

        user_content = f"{ctx_summary}\n\n{query}"
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        try:
            content, usage = self._call_deepseek(messages, config.get("temperature", 0.3))
            return {"success": True, "output": content,
                    "data": {}, "tokens": usage.get("total_tokens", 0), "error": None}
        except Exception as e:
            return {"success": False, "output": f"[llm] 调用失败: {e}",
                    "data": {}, "tokens": 0, "error": str(e)}

    def _execute_reflection(self, config: dict, query: str, context: dict) -> dict:
        """Reflection 节点：调用 reflect_answer 审核质量。"""
        ctx_summary = self._summarize_context(context)
        answer_to_review = config.get("answer", ctx_summary)

        try:
            from app.services.reflection_service import reflect_answer
            reflection = reflect_answer(
                query=query,
                answer=answer_to_review,
                tool_results=None,
                context=ctx_summary,
            )
            score = reflection.get("score", 0)
            approved = reflection.get("approved", True)
            reason = reflection.get("reason", "")
            suggestions = reflection.get("suggestions", "")

            output_parts = [
                f"评分: {score}/10",
                f"通过: {'是' if approved else '否'}",
                f"原因: {reason}",
            ]
            if not approved and suggestions:
                output_parts.append(f"建议: {suggestions}")

            output = "\n".join(output_parts)
            tokens = reflection.get("usage", {}).get("total_tokens", 0)

            return {"success": True, "output": output,
                    "data": {"score": score, "approved": approved,
                             "reason": reason, "suggestions": suggestions},
                    "tokens": tokens, "error": None}
        except Exception as e:
            return {"success": False, "output": f"[reflection] 失败: {e}",
                    "data": {}, "tokens": 0, "error": str(e)}

    # ============================================================
    # Trace 集成
    # ============================================================
    def _create_trace(self, user_id: int | None, query: str,
                      workflow_name: str) -> int | None:
        """创建 AgentTrace。"""
        try:
            from app.services.trace_service import create_trace, add_trace_step
            tid = create_trace(
                user_id=user_id or 0,
                query=query or "(workflow execution)",
                mode="workflow",
            )
            if tid:
                add_trace_step(tid, "workflow", step_name="start",
                               output_data={"workflow": workflow_name})
            return tid
        except Exception as e:
            logger.warning("[workflow_engine] trace creation failed: %s", e)
            return None

    def _add_trace_step(self, trace_id: int, step_type: str,
                        step_name: str, input_data: dict,
                        output_data: dict, duration_ms: int) -> None:
        """添加 trace step。"""
        if not trace_id:
            return
        try:
            from app.services.trace_service import add_trace_step
            add_trace_step(trace_id, step_type, step_name=step_name,
                           input_data=input_data, output_data=output_data,
                           duration_ms=duration_ms)
        except Exception as e:
            logger.warning("[workflow_engine] trace step failed: %s", e)

    def _finish_trace(self, trace_id: int, total_tokens: int, status: str) -> None:
        """完成 trace。"""
        if not trace_id:
            return
        try:
            from app.services.trace_service import finish_trace
            finish_trace(trace_id, total_tokens=total_tokens, status=status)
        except Exception as e:
            logger.warning("[workflow_engine] trace finish failed: %s", e)

    # ============================================================
    # Execution 持久化
    # ============================================================
    def _create_execution(self, workflow_id: int, user_id: int | None,
                          trace_id: int | None, input_query: str,
                          started_at: datetime) -> int | None:
        """创建 WorkflowExecution 记录。"""
        db = SessionLocal()
        try:
            exec_rec = WorkflowExecution(
                workflow_id=workflow_id,
                user_id=user_id or 0,
                trace_id=trace_id,
                status="running",
                input_query=input_query,
                started_at=started_at,
            )
            db.add(exec_rec)
            db.commit()
            db.refresh(exec_rec)
            return exec_rec.id
        except Exception as e:
            logger.error("[workflow_engine] create execution failed: %s", e)
            db.rollback()
            return None
        finally:
            db.close()

    def _finish_execution(self, execution_id: int, status: str,
                          final_output: str, node_results: list,
                          total_tokens: int, finished_at: datetime) -> None:
        """完成执行记录。"""
        db = SessionLocal()
        try:
            exec_rec = db.query(WorkflowExecution).filter(
                WorkflowExecution.id == execution_id).first()
            if exec_rec:
                exec_rec.status = status
                exec_rec.result_json = {"final_output": final_output}
                exec_rec.node_results = node_results
                exec_rec.total_tokens = total_tokens
                exec_rec.finished_at = finished_at
                total_ms = int((finished_at - exec_rec.started_at).total_seconds() * 1000) \
                    if exec_rec.started_at else 0
                exec_rec.total_duration_ms = total_ms
                db.commit()
        except Exception as e:
            logger.error("[workflow_engine] finish execution failed: %s", e)
            db.rollback()
        finally:
            db.close()

    # ============================================================
    # 查询执行记录
    # ============================================================
    def get_execution(self, execution_id: int,
                      user_id: int | None = None) -> dict | None:
        """查询执行记录（用户隔离）。"""
        db = SessionLocal()
        try:
            q = db.query(WorkflowExecution).filter(
                WorkflowExecution.id == execution_id)
            if user_id is not None:
                q = q.filter(WorkflowExecution.user_id == user_id)
            ex = q.first()
            if not ex:
                return None
            return {
                "id": ex.id,
                "workflow_id": ex.workflow_id,
                "user_id": ex.user_id,
                "trace_id": ex.trace_id,
                "status": ex.status,
                "input_query": ex.input_query,
                "result_json": ex.result_json,
                "node_results": ex.node_results,
                "total_tokens": ex.total_tokens,
                "total_duration_ms": ex.total_duration_ms,
                "started_at": ex.started_at.isoformat() if ex.started_at else None,
                "finished_at": ex.finished_at.isoformat() if ex.finished_at else None,
                "created_at": ex.created_at.isoformat() if ex.created_at else None,
            }
        finally:
            db.close()

    def list_executions(self, user_id: int, limit: int = 20) -> list[dict]:
        """列出用户的工作流执行历史。"""
        db = SessionLocal()
        try:
            execs = (db.query(WorkflowExecution)
                     .filter(WorkflowExecution.user_id == user_id)
                     .order_by(WorkflowExecution.created_at.desc())
                     .limit(limit)
                     .all())
            return [
                {
                    "id": e.id,
                    "workflow_id": e.workflow_id,
                    "status": e.status,
                    "input_query": e.input_query[:100] if e.input_query else None,
                    "total_tokens": e.total_tokens,
                    "total_duration_ms": e.total_duration_ms,
                    "started_at": e.started_at.isoformat() if e.started_at else None,
                    "finished_at": e.finished_at.isoformat() if e.finished_at else None,
                }
                for e in execs
            ]
        finally:
            db.close()

    # ============================================================
    # 辅助方法
    # ============================================================
    def _summarize_context(self, context: dict) -> str:
        """构建上下文摘要。"""
        if not context:
            return "（无前序节点输出）"
        parts = []
        for key, val in context.items():
            if isinstance(val, dict) and "output" in val:
                preview = str(val["output"])[:200]
                parts.append(f"[{key}] {preview}")
        return "\n".join(parts) if parts else "（无前序节点输出）"

    def _call_deepseek(self, messages: list[dict],
                       temperature: float = 0.3) -> tuple[str, dict]:
        """调用 DeepSeek API。"""
        payload = {
            "model": settings.DEEPSEEK_MODEL,
            "messages": messages,
            "temperature": temperature,
        }
        response = requests.post(
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            proxies={"http": None, "https": None},
            timeout=(10.0, 60.0),
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"].get("content", "")
        usage = data.get("usage", {})
        return content, usage
