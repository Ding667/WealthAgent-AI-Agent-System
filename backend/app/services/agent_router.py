"""Multi-Agent Router：编排入口。

流程:
    User Query
        │
    ManagerAgent (自动路由分析)
        │
        ├── ResearchAgent  (基金查询 + RAG)
        ├── RiskAgent      (风险分析)
        └── AdvisorAgent   (综合建议)
        │
    └──  Reflection  (可选，质量审核)
    └──  Evaluation   (自动评测)

集成:
    - AgentTrace: 全程记录步骤
    - Reflection: 质量评估 + 不通过则修正
    - Evaluation: 自动多维度评测

与现有系统兼容:
    - agent_loop / agent_plan_loop / agent_reflection_loop 完全不受影响
    - 作为新的执行路径并行存在
"""

import time

from app.core.logger import get_logger

logger = get_logger(__name__)

# 延迟创建 ManagerAgent 单例
_manager = None


def _get_manager():
    """获取 ManagerAgent 单例。"""
    global _manager
    if _manager is None:
        from app.agents.manager_agent import ManagerAgent
        _manager = ManagerAgent()
    return _manager


# ============================================================
# 主入口
# ============================================================
def run_multi_agent(
    user_id: int,
    query: str,
    enable_reflection: bool = True,
    enable_evaluation: bool = True,
    context: dict | None = None,
) -> dict:
    """执行 Multi-Agent 协作流程。

    Args:
        user_id:           用户 ID
        query:             用户问题
        enable_reflection: 是否启用 Reflection 质量审核
        enable_evaluation: 是否启用自动评测
        context:           外部上下文（可选）

    Returns:
        {
            answer: str,
            routing: {...},          # 路由策略
            agent_results: {...},    # 各 Agent 结果
            reflection: {...}|None,  # 反思结果
            evaluation: {...}|None,  # 评测结果
            total_tokens: int,
            total_duration_ms: int,
            trace_id: int,
            mode: "multi_agent",
        }
    """
    t_start = time.time()
    logger.info("[router] multi_agent start: user=%d query=%s",
                user_id, query[:60])

    # ---- 1. 创建 Trace ----
    trace_id = None
    try:
        from app.services.trace_service import create_trace
        trace_id = create_trace(user_id=user_id, query=query, mode="multi_agent")
        logger.info("[router] trace created: id=%d", trace_id)
    except Exception as e:
        logger.warning("[router] trace creation failed: %s", e)

    # ---- 2. 执行 ManagerAgent → [Research → Risk → Advisor] ----
    manager = _get_manager()
    result = manager.run(
        user_id=user_id,
        query=query,
        context=context,
        trace_id=trace_id,
    )

    final_answer = result["output"]
    total_tokens = result.get("tokens", 0)
    routing = result.get("data", {}).get("routing", {})
    agent_results = result.get("data", {}).get("agent_results", {})

    # ---- 3. Reflection 质量审核 ----
    reflection = None
    if enable_reflection:
        try:
            from app.services.reflection_service import reflect_answer
            from app.services.trace_service import add_trace_step

            ctx_summary = _build_reflection_context(result)
            t_ref = time.time()
            reflection = reflect_answer(
                query=query,
                answer=final_answer,
                tool_results=None,
                context=ctx_summary,
            )
            ref_ms = int((time.time() - t_ref) * 1000)
            ref_usage = reflection.get("usage", {})
            total_tokens += ref_usage.get("total_tokens", 0)

            # Trace: reflection
            if trace_id:
                add_trace_step(trace_id, "reflection", step_name="multi_agent_reflection",
                               output_data={
                                   "score": reflection.get("score", 0),
                                   "approved": reflection.get("approved", True),
                                   "reason": reflection.get("reason", "")[:200],
                               },
                               duration_ms=ref_ms)

            logger.info("[router] reflection: score=%d approved=%s",
                        reflection.get("score", 0), reflection.get("approved", True))

            # 不通过 → 修正
            if not reflection.get("approved", True):
                logger.info("[router] reflection NOT approved → regenerating")
                final_answer = _regenerate_with_reflection(
                    query, final_answer, reflection, result, trace_id,
                )
                if reflection:
                    reflection.pop("usage", None)
        except Exception as e:
            logger.warning("[router] reflection failed: %s", e)
            reflection = {
                "score": 5, "approved": True,
                "reason": f"Reflection 服务异常: {e}", "suggestions": "",
            }

    # ---- 4. 完成 Trace ----
    if trace_id:
        try:
            from app.services.trace_service import finish_trace
            finish_trace(trace_id, total_tokens=total_tokens, status="success")
        except Exception as e:
            logger.warning("[router] trace finish failed: %s", e)

    # ---- 5. 自动评测 ----
    evaluation = None
    if enable_evaluation and trace_id:
        try:
            from app.services.evaluation_service import evaluate_agent_trace
            evaluation = evaluate_agent_trace(trace_id, user_id)
            logger.info("[router] evaluation done: trace=%d", trace_id)
        except Exception as e:
            logger.warning("[router] evaluation failed (degraded): %s", e)

    total_duration_ms = int((time.time() - t_start) * 1000)

    logger.info("[router] multi_agent done: tokens=%d duration=%dms answer_len=%d",
                total_tokens, total_duration_ms, len(final_answer))

    return {
        "answer": final_answer,
        "routing": routing,
        "agent_results": agent_results,
        "reflection": reflection,
        "evaluation": evaluation,
        "total_tokens": total_tokens,
        "total_duration_ms": total_duration_ms,
        "trace_id": trace_id,
        "mode": "multi_agent",
    }


# ============================================================
# 辅助
# ============================================================
def _build_reflection_context(result: dict) -> str:
    """从 Multi-Agent 结果构建 Reflection 上下文。"""
    parts = []
    data = result.get("data", {})
    agent_results = data.get("agent_results", {})

    for agent_name in ["research", "risk", "advisor"]:
        ar = agent_results.get(agent_name)
        if ar and ar.get("success"):
            preview = ar.get("output", "")[:400]
            parts.append(f"[{agent_name}] {preview}")

    return "\n\n".join(parts) if parts else "（无 Agent 输出）"


def _regenerate_with_reflection(
    query: str,
    original_answer: str,
    reflection: dict,
    manager_result: dict,
    trace_id: int | None,
) -> str:
    """根据 Reflection 反馈重新生成回答。"""
    try:
        from app.services.trace_service import add_trace_step
        from app.agents.base_agent import BaseAgent

        # 使用 BaseAgent 的 LLM 能力
        agent = BaseAgent.__new__(BaseAgent)

        ctx_summary = _build_reflection_context(manager_result)
        system_prompt = (
            "你是一个专业的金融分析助手。请根据审核反馈修正你的回答。"
            "确保修正后的回答更加准确、完整、合规。"
        )
        user_message = f"""## 用户问题
{query}

## 原始回答
{original_answer}

## 审核反馈
- 评分: {reflection.get('score', 0)}/10
- 原因: {reflection.get('reason', '')}
- 建议: {reflection.get('suggestions', '')}

## 分析数据
{ctx_summary}

请根据审核反馈重新生成一个修正后的回答。"""

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        content, _ = agent._call_llm(messages, temperature=0.3, max_tokens=3000)

        # Trace: correction
        if trace_id:
            add_trace_step(trace_id, "generation", step_name="reflection_correction",
                           output_data={"answer_len": len(content)})

        logger.info("[router] regenerated answer: len=%d", len(content))
        return content
    except Exception as e:
        logger.error("[router] regeneration failed: %s", e)
        return original_answer
