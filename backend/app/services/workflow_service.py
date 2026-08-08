"""Agent Workflow Engine：可配置的多 Agent 协作流程引擎。

核心概念:
    Workflow = 一组有序的 Agent 执行步骤
    每个步骤指定 agent 名称 + 任务描述
    步骤间通过 context 传递数据
    支持 required 标记控制失败行为

用法:
    from app.services.workflow_service import (
        execute_workflow, register_workflow,
        list_workflows, seed_default_workflows,
    )
"""
import json
import time
import traceback

import requests

from app.core.config import settings
from app.core.logger import get_logger
from app.db.database import SessionLocal
from app.db.models import Workflow

logger = get_logger(__name__)

# ============================================================
# Agent Registry: 将 agent 名称映射到执行函数
# ============================================================
_agent_registry: dict[str, callable] = {}


def register_agent(name: str, handler: callable) -> None:
    """注册一个 Agent 到全局注册表。

    Args:
        name:    Agent 名称 (e.g. 'research', 'risk')
        handler: 执行函数签名: handler(query, context) -> dict
    """
    _agent_registry[name] = handler
    logger.info("[workflow] agent registered: %s", name)


def _call_llm(messages: list[dict], temperature: float = 0.3) -> tuple[str, dict]:
    """通用 LLM 调用。"""
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
    }
    try:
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
    except Exception as e:
        logger.error("[workflow] LLM call failed: %s", e)
        return f"[LLM 调用失败: {e}]", {}


# ---- 内置 Agent 实现 ----

def _research_agent(query: str, context: dict | None = None) -> dict:
    """ResearchAgent: 基金资料查询。"""
    ctx_str = json.dumps(context, ensure_ascii=False) if context else "无"
    system = """你是基金研究专家。根据用户问题，提供基金相关信息。

如果有前序 Agent 的输出，参考其中的数据。
输出格式：用自然语言描述查询到的基金信息，包含基金名称、类型、代码等。"""

    user = f"## 用户问题\n{query}\n\n## 已有上下文\n{ctx_str}\n\n请查询并提供相关基金信息。"

    t0 = time.time()
    content, usage = _call_llm([
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ])
    elapsed = int((time.time() - t0) * 1000)

    return {
        "agent": "research",
        "output": content,
        "data": {"research_result": content},
        "usage": usage,
        "duration_ms": elapsed,
        "success": True,
    }


def _risk_agent(query: str, context: dict | None = None) -> dict:
    """RiskAgent: 风险分析。"""
    ctx_str = json.dumps(context, ensure_ascii=False) if context else "无"
    system = """你是风险分析专家。根据用户问题和已有数据，分析投资风险。

从以下维度分析：
1. 基金类型风险（股票型/债券型/混合型）
2. 最大回撤风险
3. 波动率分析
4. 适合的投资者类型

输出用自然语言描述，分点说明。"""

    user = f"## 用户问题\n{query}\n\n## 已有数据\n{ctx_str}\n\n请进行风险分析。"

    t0 = time.time()
    content, usage = _call_llm([
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ])
    elapsed = int((time.time() - t0) * 1000)

    return {
        "agent": "risk",
        "output": content,
        "data": {"risk_result": content},
        "usage": usage,
        "duration_ms": elapsed,
        "success": True,
    }


def _advisor_agent(query: str, context: dict | None = None) -> dict:
    """AdvisorAgent: 投资建议合成。"""
    ctx_str = json.dumps(context, ensure_ascii=False) if context else "无"
    system = """你是财富管理顾问。综合前序分析结果，为用户提供专业的投资建议。

要求：
1. 综合基金研究数据和风险分析结论
2. 给出明确的投资建议或资产配置方案
3. 提示注意事项和风险
4. 用通俗易懂的语言表达"""

    user = f"## 用户问题\n{query}\n\n## 综合分析数据\n{ctx_str}\n\n请给出投资建议。"

    t0 = time.time()
    content, usage = _call_llm([
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ])
    elapsed = int((time.time() - t0) * 1000)

    return {
        "agent": "advisor",
        "output": content,
        "data": {"advisor_result": content},
        "usage": usage,
        "duration_ms": elapsed,
        "success": True,
    }


def _compliance_agent(query: str, context: dict | None = None) -> dict:
    """ComplianceAgent: 合规审查。"""
    ctx_str = json.dumps(context, ensure_ascii=False) if context else "无"
    system = """你是金融合规审查专家。审查投资建议是否符合合规要求。

检查清单：
1. 是否有"稳赚不赔""保证收益"等违规承诺
2. 是否充分提示了投资风险
3. 是否推荐了具体产品代码（需要风险提示）
4. 语言是否客观、专业、合规

如果全部合规，回复"审查通过"。如果有问题，列出具体问题和修改建议。"""

    user = f"## 用户问题\n{query}\n\n## 投资建议\n{ctx_str}\n\n请进行合规审查。"

    t0 = time.time()
    content, usage = _call_llm([
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ])
    elapsed = int((time.time() - t0) * 1000)

    passed = "通过" in content or "合规" in content
    return {
        "agent": "compliance",
        "output": content,
        "data": {"compliance_result": content, "passed": passed},
        "usage": usage,
        "duration_ms": elapsed,
        "success": True,
    }


# 注册内置 Agent
register_agent("research", _research_agent)
register_agent("risk", _risk_agent)
register_agent("advisor", _advisor_agent)
register_agent("compliance", _compliance_agent)


# ============================================================
# 默认 Workflow 定义
# ============================================================
DEFAULT_WORKFLOWS = [
    {
        "name": "基金分析流程",
        "description": "标准基金分析：查询 → 风险分析 → 投资建议 → 合规审查",
        "steps": [
            {"agent": "research", "task": "查询基金基本信息，了解基金类型、业绩、持仓等数据", "required": True},
            {"agent": "risk", "task": "基于基金数据，分析该基金的风险特征", "required": True},
            {"agent": "advisor", "task": "综合研究与风险数据，生成专业投资建议", "required": True},
            {"agent": "compliance", "task": "审查投资建议的合规性，确保无违规表述", "required": False},
        ],
    },
    {
        "name": "快速风险评估",
        "description": "轻量流程：仅查询 + 风险分析",
        "steps": [
            {"agent": "research", "task": "查询基金信息", "required": True},
            {"agent": "risk", "task": "分析风险", "required": True},
        ],
    },
    {
        "name": "合规审查流程",
        "description": "仅执行合规审查，用于审核已有建议",
        "steps": [
            {"agent": "compliance", "task": "审查投资建议合规性", "required": True},
        ],
    },
]


# ============================================================
# 种子数据
# ============================================================
def seed_default_workflows() -> None:
    """初始化默认工作流（仅当无记录时）。"""
    db = SessionLocal()
    try:
        existing = db.query(Workflow).first()
        if existing:
            return

        for wf_data in DEFAULT_WORKFLOWS:
            wf = Workflow(
                name=wf_data["name"],
                description=wf_data["description"],
                steps=wf_data["steps"],
                enabled=True,
            )
            db.add(wf)
        db.commit()
        logger.info("[workflow] seeded %d default workflows", len(DEFAULT_WORKFLOWS))
    finally:
        db.close()


# ============================================================
# CRUD
# ============================================================
def register_workflow(name: str, steps: list[dict], description: str = "", enabled: bool = True) -> dict | None:
    """注册一个新的工作流。

    Args:
        name:        工作流名称（唯一）
        steps:       步骤列表 [{"agent":"", "task":"", "required":true}]
        description: 工作流描述
        enabled:     是否启用

    Returns:
        {id, name, steps, description, enabled}
    """
    # 验证 steps 格式
    for i, step in enumerate(steps):
        if "agent" not in step:
            logger.warning("[workflow] step %d missing 'agent'", i)
            return None
        if step["agent"] not in _agent_registry:
            logger.warning("[workflow] unknown agent: %s", step["agent"])
            # 不阻断，允许注册未实现 agent（后续可补）

    db = SessionLocal()
    try:
        wf = Workflow(
            name=name,
            description=description,
            steps=steps,
            enabled=enabled,
        )
        db.add(wf)
        db.commit()
        db.refresh(wf)
        logger.info("[workflow] registered: name=%s steps=%d", name, len(steps))
        return wf_to_dict(wf)
    except Exception as e:
        logger.error("[workflow] register failed: %s", e)
        db.rollback()
        return None
    finally:
        db.close()


def list_workflows(enabled_only: bool = False) -> list[dict]:
    """列出所有工作流。

    Args:
        enabled_only: 仅返回启用的工作流

    Returns:
        [{id, name, description, steps_count, enabled, created_at}]
    """
    db = SessionLocal()
    try:
        query = db.query(Workflow).order_by(Workflow.created_at.desc())
        if enabled_only:
            query = query.filter(Workflow.enabled == True)

        workflows = query.all()
        return [
            {
                "id": w.id,
                "name": w.name,
                "description": w.description,
                "steps_count": len(w.steps) if w.steps else 0,
                "steps": w.steps,
                "enabled": w.enabled,
                "created_at": w.created_at.isoformat() if w.created_at else None,
            }
            for w in workflows
        ]
    finally:
        db.close()


def get_workflow(workflow_id: int) -> dict | None:
    """获取单个工作流详情。"""
    db = SessionLocal()
    try:
        wf = db.query(Workflow).filter(Workflow.id == workflow_id).first()
        if not wf:
            return None
        return wf_to_dict(wf)
    finally:
        db.close()


def wf_to_dict(wf: Workflow) -> dict:
    """Workflow ORM → dict。"""
    return {
        "id": wf.id,
        "name": wf.name,
        "description": wf.description,
        "steps": wf.steps,
        "enabled": wf.enabled,
        "created_at": wf.created_at.isoformat() if wf.created_at else None,
    }


# ============================================================
# 执行引擎
# ============================================================
def execute_workflow(
    workflow_id: int,
    query: str,
    user_id: int = 0,
    stop_on_failure: bool = False,
) -> dict | None:
    """执行一个工作流。

    流程:
        1. 加载工作流定义
        2. 验证 Agent 可用性
        3. 逐步执行，每步将输出累积到 context
        4. 记录每步状态、耗时、输出
        5. 汇总最终结果

    Args:
        workflow_id:     工作流 ID
        query:           用户问题
        user_id:         用户 ID（日志用）
        stop_on_failure: True 时遇到 required 步骤失败即中止；
                         False 时跳过失败步骤继续执行（默认）

    Returns:
        {
            "workflow_id": int,
            "workflow_name": str,
            "query": str,
            "total_steps": int,
            "completed_steps": int,
            "failed_steps": int,
            "status": "completed" | "partial" | "failed",
            "final_output": str,
            "steps": [{agent, task, status, output, duration_ms, error}],
            "total_duration_ms": int,
            "total_tokens": int,
        }
    """
    # 加载工作流
    wf_dict = get_workflow(workflow_id)
    if not wf_dict:
        logger.warning("[workflow] not found: id=%d", workflow_id)
        return None

    steps = wf_dict["steps"]
    if not steps:
        logger.warning("[workflow] no steps in workflow: id=%d", workflow_id)
        return None

    logger.info("[workflow] executing: name=%s query=%s steps=%d",
                wf_dict["name"], query[:60], len(steps))

    t_total_start = time.time()

    context: dict[str, dict] = {}
    step_results = []
    completed = 0
    failed = 0
    total_tokens = 0
    final_output = ""
    workflow_status = "completed"

    for idx, step in enumerate(steps):
        agent_name = step.get("agent", "")
        task = step.get("task", "")
        required = step.get("required", True)

        logger.info("[workflow] step %d/%d: agent=%s task=%s required=%s",
                    idx + 1, len(steps), agent_name, task[:40], required)

        step_result = {
            "index": idx + 1,
            "agent": agent_name,
            "task": task,
            "required": required,
            "status": "pending",
            "output": "",
            "duration_ms": 0,
            "error": None,
        }

        # 检查 Agent 是否已注册
        handler = _agent_registry.get(agent_name)
        if not handler:
            err_msg = f"未注册的 Agent: {agent_name}"
            logger.warning("[workflow] %s", err_msg)
            step_result["status"] = "failed"
            step_result["error"] = err_msg
            step_results.append(step_result)
            failed += 1
            if required and stop_on_failure:
                workflow_status = "failed"
                break
            continue

        # 执行 Agent
        try:
            result = handler(query, context)

            output = result.get("output", "")
            usage = result.get("usage", {})
            duration = result.get("duration_ms", 0)
            success = result.get("success", True)

            step_result["output"] = output
            step_result["duration_ms"] = duration
            step_result["status"] = "completed" if success else "failed"

            total_tokens += usage.get("total_tokens", 0)
            completed += 1

            # 累积到上下文
            context[agent_name] = {
                "task": task,
                "output": output,
                "data": result.get("data", {}),
            }

            # 最后一个 agent 的输出作为最终结果
            final_output = output

            logger.info("[workflow] step %d done: agent=%s duration=%dms success=%s",
                        idx + 1, agent_name, duration, success)

        except Exception as e:
            err_detail = f"{type(e).__name__}: {e}"
            logger.error("[workflow] step %d error: %s", idx + 1, err_detail)
            logger.error(traceback.format_exc())

            step_result["status"] = "failed"
            step_result["error"] = err_detail
            step_results.append(step_result)
            failed += 1

            if required:
                workflow_status = "partial"
                if stop_on_failure:
                    workflow_status = "failed"
                    break
            continue

        step_results.append(step_result)

    total_duration = int((time.time() - t_total_start) * 1000)

    report = {
        "workflow_id": workflow_id,
        "workflow_name": wf_dict["name"],
        "query": query,
        "total_steps": len(steps),
        "completed_steps": completed,
        "failed_steps": failed,
        "status": workflow_status,
        "final_output": final_output,
        "steps": step_results,
        "total_duration_ms": total_duration,
        "total_tokens": total_tokens,
    }

    logger.info("[workflow] done: status=%s completed=%d/%d duration=%dms tokens=%d",
                workflow_status, completed, len(steps), total_duration, total_tokens)

    return report


# ============================================================
# Phase 10-18: 节点式 Workflow 执行引擎
# ============================================================

from app.db.models import WorkflowNode, WorkflowExecution


def create_workflow_with_nodes(
    name: str,
    nodes: list[dict],
    description: str = "",
    status: str = "active",
    tenant_id: int | None = None,
) -> dict | None:
    """创建基于节点的 Workflow。

    Args:
        name:        工作流名称
        nodes:       节点列表 [{node_type, node_name, config_json?, order_index?}]
        description: 描述
        status:      active/draft/archived
        tenant_id:   租户 ID

    Returns:
        {id, name, nodes: [{id, node_type, node_name, config_json, order_index}]}
    """
    valid_types = {"agent", "tool", "rag", "condition", "human"}
    for node in nodes:
        if node.get("node_type") not in valid_types:
            logger.warning("[workflow] invalid node_type: %s", node.get("node_type"))
            return None

    db = SessionLocal()
    try:
        wf = Workflow(
            name=name,
            description=description,
            status=status,
            enabled=(status == "active"),
            tenant_id=tenant_id,
        )
        db.add(wf)
        db.flush()

        created_nodes = []
        for i, node_data in enumerate(nodes):
            order = node_data.get("order_index", i)
            node = WorkflowNode(
                workflow_id=wf.id,
                node_type=node_data["node_type"],
                node_name=node_data.get("node_name", f"{node_data['node_type']}-{i}"),
                config_json=node_data.get("config_json"),
                order_index=order,
            )
            db.add(node)
            db.flush()
            created_nodes.append({
                "id": node.id,
                "node_type": node.node_type,
                "node_name": node.node_name,
                "config_json": node.config_json,
                "order_index": node.order_index,
            })

        db.commit()
        logger.info("[workflow] node-based created: name=%s nodes=%d", name, len(created_nodes))
        return {
            "id": wf.id,
            "name": wf.name,
            "description": wf.description,
            "status": wf.status,
            "nodes": created_nodes,
            "created_at": wf.created_at.isoformat() if wf.created_at else None,
        }
    except Exception as e:
        logger.error("[workflow] node-based create failed: %s", e)
        db.rollback()
        return None
    finally:
        db.close()


def get_workflow_with_nodes(workflow_id: int) -> dict | None:
    """获取工作流详情（含节点列表）。"""
    db = SessionLocal()
    try:
        wf = db.query(Workflow).filter(Workflow.id == workflow_id).first()
        if not wf:
            return None
        nodes = (db.query(WorkflowNode)
                 .filter(WorkflowNode.workflow_id == workflow_id)
                 .order_by(WorkflowNode.order_index)
                 .all())
        return {
            "id": wf.id,
            "name": wf.name,
            "description": wf.description,
            "status": wf.status,
            "enabled": wf.enabled,
            "tenant_id": wf.tenant_id,
            "created_at": wf.created_at.isoformat() if wf.created_at else None,
            "nodes": [
                {
                    "id": n.id,
                    "node_type": n.node_type,
                    "node_name": n.node_name,
                    "config_json": n.config_json,
                    "order_index": n.order_index,
                }
                for n in nodes
            ],
        }
    finally:
        db.close()


def execute_node(
    node_type: str,
    config: dict | None,
    query: str,
    user_id: int,
    context: dict,
) -> dict:
    """执行单个工作流节点。

    Args:
        node_type: agent / tool / rag / condition / human
        config:    节点配置
        query:     用户原始问题
        user_id:   用户 ID
        context:   前序节点累积的上下文

    Returns:
        {success, output, data, usage, duration_ms, error}
    """
    t0 = time.time()
    config = config or {}

    try:
        if node_type == "agent":
            return _execute_agent_node(config, query, user_id, context, t0)

        elif node_type == "tool":
            return _execute_tool_node(config, query, context, t0)

        elif node_type == "rag":
            return _execute_rag_node(config, query, user_id, context, t0)

        elif node_type == "condition":
            return _execute_condition_node(config, query, context, t0)

        elif node_type == "human":
            return _execute_human_node(config, query, context, t0)

        else:
            return _make_result(False, f"未知节点类型: {node_type}", t0,
                               error=f"unknown node_type: {node_type}")

    except Exception as e:
        elapsed = int((time.time() - t0) * 1000)
        logger.error("[workflow] execute_node failed: type=%s error=%s", node_type, e)
        return {
            "success": False,
            "output": f"[{node_type}] 执行失败: {e}",
            "data": {},
            "usage": {},
            "duration_ms": elapsed,
            "error": f"{type(e).__name__}: {e}",
        }


def _make_result(success: bool, output: str, t0: float,
                 data: dict | None = None, usage: dict | None = None,
                 error: str | None = None) -> dict:
    return {
        "success": success,
        "output": output,
        "data": data or {},
        "usage": usage or {},
        "duration_ms": int((time.time() - t0) * 1000),
        "error": error,
    }


def _execute_agent_node(config: dict, query: str, user_id: int,
                        context: dict, t0: float) -> dict:
    """Agent 节点：调用 agent_reflection_loop。"""
    agent_name = config.get("agent_name", "research")
    agent_prompt = config.get("prompt", "")

    ctx_summary = _build_context_summary(context)
    enhanced_query = f"{ctx_summary}\n\n## 当前任务\n{query}"

    if agent_prompt:
        enhanced_query = f"{agent_prompt}\n\n{enhanced_query}"

    try:
        from app.services.agent_service import agent_reflection_loop
        result = agent_reflection_loop(user_id=user_id, query=enhanced_query)
        output = result.get("answer", "")
        usage = result.get("usage", {})
        return _make_result(True, output, t0,
                          data={"agent": agent_name, "result": result},
                          usage=usage)
    except Exception as e:
        return _make_result(False, f"[agent:{agent_name}] 调用失败", t0,
                          error=str(e))


def _execute_tool_node(config: dict, query: str, context: dict, t0: float) -> dict:
    """Tool 节点：调用 ToolManager。"""
    tool_name = config.get("tool_name", "")
    tool_args = config.get("tool_args", {})

    if not tool_name:
        return _make_result(False, "tool 节点缺少 tool_name", t0,
                          error="missing tool_name")

    try:
        from app.services.tools import tool_manager
        resolved_args = dict(tool_args)
        for key, value in resolved_args.items():
            if isinstance(value, str) and value.startswith("$"):
                ctx_key = value[1:]
                if ctx_key in context:
                    resolved_args[key] = context[ctx_key].get("output", value)

        result = tool_manager.execute(tool_name, **resolved_args)
        import json

        # 工具返回 error 键视为执行失败
        if isinstance(result, dict) and "error" in result:
            err_msg = result["error"]
            output = f"[tool:{tool_name}] 错误: {err_msg}"
            return _make_result(False, output, t0,
                              data={"tool_name": tool_name, "result": result},
                              error=err_msg)

        output = json.dumps(result, ensure_ascii=False)
        if len(output) > 2000:
            output = output[:2000] + "..."
        return _make_result(True, output, t0,
                          data={"tool_name": tool_name, "result": result})
    except Exception as e:
        return _make_result(False, f"[tool:{tool_name}] 调用失败", t0,
                          error=str(e))


def _execute_rag_node(config: dict, query: str, user_id: int,
                      context: dict, t0: float) -> dict:
    """RAG 节点：调用 build_context。"""
    search_query = config.get("search_query", query)

    try:
        from app.services.rag_service import build_context
        rag = build_context(user_id=user_id, query=search_query)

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
        return _make_result(True, output, t0,
                          data={"memory_count": len(memory_items),
                                "knowledge_count": len(knowledge_items)})
    except Exception as e:
        return _make_result(False, "[rag] 查询失败", t0, error=str(e))


def _execute_condition_node(config: dict, query: str, context: dict, t0: float) -> dict:
    """Condition 节点：根据条件判断下一步。"""
    condition_field = config.get("field", "")
    condition_op = config.get("operator", "exists")
    condition_value = config.get("value")

    result = _resolve_context_value(context, condition_field)

    passed = False
    if condition_op == "exists":
        passed = result is not None
    elif condition_op == "equals":
        passed = str(result) == str(condition_value) if result is not None else False
    elif condition_op == "contains":
        passed = str(condition_value) in str(result) if result is not None else False
    elif condition_op == "greater_than":
        try:
            passed = float(result) > float(condition_value) if result is not None else False
        except (ValueError, TypeError):
            passed = False

    output = f"条件判断: field={condition_field} op={condition_op} value={condition_value} -> {passed}"
    return _make_result(True, output, t0,
                      data={"passed": passed, "field": condition_field,
                            "operator": condition_op, "value": condition_value})


def _execute_human_node(config: dict, query: str, context: dict, t0: float) -> dict:
    """Human 节点：人工确认（预留）。"""
    prompt = config.get("prompt", "请确认是否继续执行？")
    return _make_result(True, f"[人工确认] {prompt}\n（自动通过 - 预留节点）", t0,
                      data={"approved": True, "auto_approved": True})


def _resolve_context_value(context: dict, path: str):
    """从上下文中解析值，支持 'agent_name.field' 路径。"""
    if not path:
        return None
    parts = path.split(".")
    current = context
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _build_context_summary(context: dict) -> str:
    """构建上下文摘要字符串。"""
    if not context:
        return "（无前序节点输出）"
    parts = []
    for key, val in context.items():
        if isinstance(val, dict) and "output" in val:
            preview = str(val["output"])[:200]
            parts.append(f"## {key} 输出\n{preview}")
    return "\n\n".join(parts) if parts else "（无前序节点输出）"


# ============================================================
# 节点式 Workflow 执行（含 Trace + Evaluation）
# ============================================================

def execute_workflow_full(
    workflow_id: int,
    query: str,
    user_id: int,
) -> dict | None:
    """完整执行节点式 Workflow（生成 Trace 并自动 Evaluation）。

    优先使用 nodes，如果没有 nodes 则回退到旧版 steps 模式。

    Returns:
        {
            execution_id, workflow_id, workflow_name, query,
            status, final_output, node_results: [...],
            total_duration_ms, total_tokens, trace_id
        }
    """
    from app.services.trace_service import create_trace, add_trace_step, finish_trace
    from app.services.evaluation_service import evaluate_agent_trace

    wf_dict = get_workflow_with_nodes(workflow_id)
    if not wf_dict:
        logger.warning("[workflow] not found: id=%d", workflow_id)
        return None

    nodes = wf_dict.get("nodes", [])
    if not nodes:
        logger.info("[workflow] no nodes, falling back to legacy steps execution")
        result = execute_workflow(workflow_id, query, user_id)
        if result is None:
            return None
        return _save_execution(workflow_id, user_id, query, result)

    logger.info("[workflow] full exec: name=%s nodes=%d user=%d",
                wf_dict["name"], len(nodes), user_id)

    trace_id = create_trace(user_id=user_id, query=query, mode="workflow")
    add_trace_step(trace_id, "workflow", step_name="start",
                   output_data={"workflow_name": wf_dict["name"], "nodes": len(nodes)})

    t_total = time.time()

    db = SessionLocal()
    try:
        exec_rec = WorkflowExecution(
            workflow_id=workflow_id,
            user_id=user_id,
            trace_id=trace_id,
            status="running",
            input_query=query,
        )
        db.add(exec_rec)
        db.commit()
        db.refresh(exec_rec)
        execution_id = exec_rec.id
    finally:
        db.close()

    context: dict[str, dict] = {}
    node_results = []
    completed = 0
    failed = 0
    total_tokens = 0
    final_output = ""
    workflow_status = "completed"

    for idx, node in enumerate(nodes):
        node_type = node["node_type"]
        node_name = node["node_name"]
        config = node.get("config_json") or {}

        logger.info("[workflow] node %d/%d: type=%s name=%s",
                    idx + 1, len(nodes), node_type, node_name)

        result = execute_node(node_type, config, query, user_id, context)
        duration = result["duration_ms"]

        nr = {
            "node_id": node["id"],
            "node_type": node_type,
            "node_name": node_name,
            "status": "completed" if result["success"] else "failed",
            "output": result["output"][:2000],
            "duration_ms": duration,
            "error": result.get("error"),
        }
        node_results.append(nr)

        if result["success"]:
            completed += 1
            total_tokens += result["usage"].get("total_tokens", 0)
            context[node_name] = {
                "output": result["output"],
                "data": result.get("data", {}),
            }
            final_output = result["output"]
        else:
            failed += 1

        add_trace_step(trace_id, f"workflow_{node_type}", step_name=node_name,
                       input_data={"config": {k: v for k, v in config.items()
                                             if k != "prompt"}},
                       output_data={"success": result["success"],
                                    "output_len": len(result["output"]),
                                    "error": result.get("error")},
                       duration_ms=duration)

        _update_execution_progress(execution_id, idx + 1, node_results,
                                   total_tokens, int((time.time() - t_total) * 1000))

        if not result["success"] and config.get("stop_on_failure"):
            workflow_status = "failed"
            break

    total_duration = int((time.time() - t_total) * 1000)

    if failed > 0 and workflow_status != "failed":
        workflow_status = "partial"

    _finalize_execution(execution_id, workflow_status, final_output,
                        node_results, total_tokens, total_duration)

    finish_trace(trace_id, total_tokens=total_tokens,
                 status="success" if workflow_status == "completed" else workflow_status)

    try:
        evaluate_agent_trace(trace_id, user_id)
    except Exception as e:
        logger.warning("[workflow] auto-evaluation failed: %s", e)

    report = {
        "execution_id": execution_id,
        "workflow_id": workflow_id,
        "workflow_name": wf_dict["name"],
        "query": query,
        "status": workflow_status,
        "final_output": final_output,
        "node_results": node_results,
        "total_duration_ms": total_duration,
        "total_tokens": total_tokens,
        "trace_id": trace_id,
    }

    logger.info("[workflow] full exec done: status=%s nodes=%d/%d duration=%dms",
                workflow_status, completed, len(nodes), total_duration)
    return report


def _save_execution(workflow_id: int, user_id: int, query: str,
                    result: dict) -> dict:
    """保存旧版 steps 模式的执行记录。"""
    db = SessionLocal()
    try:
        exec_rec = WorkflowExecution(
            workflow_id=workflow_id,
            user_id=user_id,
            status=result.get("status", "completed"),
            input_query=query,
            result_json=result,
            node_results=result.get("steps"),
            total_tokens=result.get("total_tokens", 0),
            total_duration_ms=result.get("total_duration_ms", 0),
        )
        db.add(exec_rec)
        db.commit()
        db.refresh(exec_rec)
        result["execution_id"] = exec_rec.id
        return result
    except Exception as e:
        logger.error("[workflow] save execution failed: %s", e)
        db.rollback()
        return result
    finally:
        db.close()


def _update_execution_progress(execution_id: int, current_index: int,
                               node_results: list, total_tokens: int,
                               total_duration_ms: int) -> None:
    """更新执行进度。"""
    db = SessionLocal()
    try:
        exec_rec = db.query(WorkflowExecution).filter(
            WorkflowExecution.id == execution_id).first()
        if exec_rec:
            exec_rec.current_node_index = current_index
            exec_rec.node_results = node_results
            exec_rec.total_tokens = total_tokens
            exec_rec.total_duration_ms = total_duration_ms
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def _finalize_execution(execution_id: int, status: str, final_output: str,
                        node_results: list, total_tokens: int,
                        total_duration_ms: int) -> None:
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
            exec_rec.total_duration_ms = total_duration_ms
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def get_workflow_execution(execution_id: int, user_id: int | None = None) -> dict | None:
    """查询执行记录。

    Args:
        execution_id: 执行 ID
        user_id:      用户 ID（可选，用于隔离）

    Returns:
        {id, workflow_id, status, input_query, result_json, node_results, ...}
    """
    db = SessionLocal()
    try:
        q = db.query(WorkflowExecution).filter(WorkflowExecution.id == execution_id)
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
            "current_node_index": ex.current_node_index,
            "input_query": ex.input_query,
            "result_json": ex.result_json,
            "node_results": ex.node_results,
            "total_tokens": ex.total_tokens,
            "total_duration_ms": ex.total_duration_ms,
            "created_at": ex.created_at.isoformat() if ex.created_at else None,
        }
    finally:
        db.close()


def list_workflow_executions(user_id: int, limit: int = 20) -> list[dict]:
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
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in execs
        ]
    finally:
        db.close()
