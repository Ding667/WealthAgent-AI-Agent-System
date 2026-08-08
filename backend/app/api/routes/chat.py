"""聊天接口：Agent 模式 — Memory + RAG + Tools + Conversation Memory。

Phase 10-80: 增加 AgentTrace 记录，让 Trace 页面有真实数据。
"""
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.services.agent_service import agent_loop_with_rag
from app.services.memory_service import add_memory
from app.services.memory_extractor import extract_memory
from app.services.usage_service import save_usage
from app.services.conversation_service import (
    get_session,
    get_recent_messages,
    save_message,
)
from app.services.trace_service import create_trace, add_trace_step, finish_trace
from app.db.database import SessionLocal
from app.db.models import ChatHistory, User
from app.core.config import settings
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.schemas.chat import ChatOut
from app.services.user_feedback_service import (
    submit_feedback,
    get_feedback,
    get_combined_score,
    get_user_feedback_stats,
)
from app.services.security_service import (
    sanitize_input,
    sanitize_output,
    check_tool_permission,
)
from app.security.rate_limiter import rate_limit

logger = get_logger(__name__)
router = APIRouter()


@router.post("/chat", response_model=ChatOut)
def chat(
    message: str,
    session_id: int | None = None,
    current_user: User = Depends(get_current_user),
    _rl: None = Depends(rate_limit("chat")),
):
    """Agent 对话：Memory + RAG + Tools + Conversation Memory。

    需要 Authorization header: Bearer <token>

    可选参数:
        session_id:  会话 ID，提供后自动加载历史对话上下文

    流程：
    1. [可选] 验证 session 归属 + 加载历史消息
    2. agent_loop_with_rag: RAG上下文 + 工具调用 → 最终回答
    3. [可选] 保存 user/assistant 消息到 session
    4. 提取新记忆
    5. 保存 ChatHistory
    """
    user_id = current_user.id
    logger.info("[chat] user_id=%d session=%s message=%s", user_id, session_id, message)

    # ===== 步骤0: 安全检查（Prompt Injection + 敏感信息过滤） =====
    security = sanitize_input(message)
    if security["blocked"]:
        logger.warning("[chat] BLOCKED injection: user=%d reason=%s", user_id, security["block_reason"])
        raise HTTPException(status_code=400, detail=f"输入被安全策略拦截: {security['block_reason']}")
    if security["warnings"]:
        logger.warning("[chat] security warnings: %s", security["warnings"])
    message = security["sanitized_query"]

    # ===== 步骤1: [可选] 验证会话归属 + 加载历史 =====
    history_messages = None
    if session_id is not None:
        session = get_session(session_id, user_id)
        if session is None:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")

        # 加载最近 10 轮历史消息
        recent = get_recent_messages(session_id, limit=10)
        history_messages = [
            {"role": m.role, "content": m.content}
            for m in recent
        ]
        logger.info("[chat] loaded %d history messages from session=%d", len(history_messages), session_id)

        # 先保存当前 user 消息
        save_message(session_id, "user", message)

    # ===== 步骤2: Agent + RAG 一体化调用（含 Trace 记录） =====
    request_id = str(uuid.uuid4())
    trace_id = create_trace(
        user_id=user_id,
        query=message,
        mode="direct",
        session_id=session_id,
        request_id=request_id,
    )

    t0 = time.time()
    result = agent_loop_with_rag(
        user_id=user_id,
        query=message,
        history_messages=history_messages,
    )
    elapsed_ms = int((time.time() - t0) * 1000)
    answer = result["answer"]
    usage = result["usage"]
    tool_calls = result["tool_calls"]

    # 记录 Trace 步骤
    if trace_id:
        add_trace_step(trace_id, "rag", step_name="RAG检索",
                       input_data={"query": message},
                       output_data={"chunks": result.get("knowledge_chunks", 0),
                                    "scores": result.get("knowledge_scores", [])})
        if tool_calls:
            for tc in tool_calls:
                add_trace_step(trace_id, "tool", step_name=tc["name"],
                               input_data=tc.get("args", {}),
                               output_data=tc.get("result", {}))
        add_trace_step(trace_id, "generation", step_name="LLM生成",
                       output_data={"answer": answer[:500]},
                       duration_ms=elapsed_ms)
        finish_trace(
            trace_id,
            total_tokens=usage.get("total_tokens", 0),
            status="success",
        )

    # 触发异步评测
    if trace_id:
        try:
            from app.tasks.async_tasks import async_evaluate_trace
            async_evaluate_trace.delay(task_id=0, user_id=user_id, trace_id=trace_id)
            logger.info("[chat] evaluation triggered: trace=%d", trace_id)
        except Exception as e:
            logger.warning("[chat] evaluation trigger failed: %s", e)

    logger.info("[chat] ai_call request_id=%s tokens=%s tools=%d",
                request_id, usage.get("total_tokens", 0), len(tool_calls))

    # ===== 步骤3: [可选] 保存 assistant 回答 =====
    if session_id is not None:
        save_message(session_id, "assistant", answer)

    # ===== 保存 AI 使用统计 =====
    save_usage(
        user_id=user_id,
        request_id=request_id,
        model=settings.DEEPSEEK_MODEL,
        usage=usage,
        api_type="chat",
    )

    # ===== 步骤4: 判断是否需要保存新记忆 =====
    extract_result = extract_memory(message)
    logger.info("[chat] memory_extract: should_remember=%s type=%s", extract_result["should_remember"], extract_result.get("memory_type"))

    if extract_result["should_remember"]:
        _, status = add_memory(
            user_id=user_id,
            content=extract_result["content"],
            memory_type=extract_result["memory_type"],
        )
        logger.info("[chat] memory %s: [%s] %s", status, extract_result["memory_type"], extract_result["content"])
    else:
        status = "none"

    # ===== 步骤5: 保存聊天记录 =====
    # 输出安全过滤
    safe_answer, answer_redacted = sanitize_output(answer)
    if answer_redacted > 0:
        logger.warning("[chat] output filtered: %d敏感信息 removed", answer_redacted)

    db2 = SessionLocal()
    try:
        history = ChatHistory(
            user_id_fk=user_id,
            message=message,
            answer=safe_answer,
        )
        db2.add(history)
        db2.commit()
    finally:
        db2.close()

    return {
        "question": message,
        "answer": safe_answer,
        "trace_id": trace_id,
        "rag_sources": result.get("rag_sources", []),
        "memory_saved": extract_result["should_remember"],
        "memory_status": status,
    }


# ============================================================
# User Feedback 端点
# ============================================================

@router.post("/chat/{trace_id}/feedback")
def api_submit_feedback(
    trace_id: int,
    rating: int,
    comment: str = "",
    current_user: User = Depends(get_current_user),
):
    """提交用户对 Agent 回答的评价（1-5 星）。

    同一 trace_id 重复提交会覆盖之前的评价。
    """
    if rating < 1 or rating > 5:
        raise HTTPException(status_code=400, detail="rating 必须在 1-5 之间")

    result = submit_feedback(
        trace_id=trace_id,
        user_id=current_user.id,
        rating=rating,
        comment=comment,
    )
    if result is None:
        raise HTTPException(status_code=400, detail="提交评价失败（trace 不存在或参数无效）")

    return {"message": "评价提交成功", "feedback": result}


@router.get("/chat/{trace_id}/feedback")
def api_get_feedback(
    trace_id: int,
    current_user: User = Depends(get_current_user),
):
    """查询用户对某次对话的评价。"""
    result = get_feedback(trace_id=trace_id, user_id=current_user.id)
    if result is None:
        raise HTTPException(status_code=404, detail="未找到评价")
    return result


@router.get("/chat/{trace_id}/combined-score")
def api_combined_score(
    trace_id: int,
    current_user: User = Depends(get_current_user),
):
    """获取人机综合评分（用户评价 + AI 评测）。"""
    result = get_combined_score(trace_id=trace_id)
    if result is None:
        raise HTTPException(status_code=404, detail="暂无评分数据")
    return result


@router.get("/chat/feedback/stats")
def api_feedback_stats(
    current_user: User = Depends(get_current_user),
):
    """获取当前用户的评价统计数据。"""
    result = get_user_feedback_stats(user_id=current_user.id)
    return result
