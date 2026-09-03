"""流式聊天接口：Agent 模式 — Tool Calling + RAG 知识库 + 真正 token 级流式输出。

执行流程：
    1. 构建 RAG 上下文（Memory + 知识库）
    2. 非流式调用 DeepSeek（带 tools）→ 判断是否需要工具
    3. 如果需要工具：执行工具 → 发送 SSE tool_call 事件 → 记录 Trace
    4. 流式输出最终回答（带工具结果的上下文）
    5. 发送 RAG 来源信息
"""
import json
import uuid
import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.agent_service import build_rag_prompt
from app.services.deepseek import chat_completion, chat_stream, is_deepseek_configured
from app.services.usage_service import save_usage
from app.services.conversation_service import (
    get_session,
    get_recent_messages,
    save_message,
    update_session_title,
    count_messages,
)
from app.services.financial_capture_service import (
    extract_financial_records_hybrid, get_pending_capture,
    update_capture, resolve_capture, capture_hint_for_message,
)
from app.services.trace_service import create_trace, add_trace_step, finish_trace
from app.services.memory_extractor import extract_memory
from app.services.memory_service import add_memory
from app.services.security_service import sanitize_input, sanitize_output
from app.services.auth_service import get_user_level
from app.services.tools import TOOL_DEFINITIONS
from app.services.tools.lifecycle import get_active_tool_definitions
from app.services.tools.execution_kernel import tool_execution_kernel
from app.services.tools.execution_context import ExecutionContext
from app.services.system_log_service import record_system_log
from app.db.database import SessionLocal
from app.db.models import User, ChatHistory
from app.core.config import settings
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.security.rate_limiter import rate_limit

import re
from typing import List, Dict, Any, Optional

# DeepSeek DSML 标签正则（用于过滤模型在 content 中输出的内部工具调用标记）
# 截图中的实际格式: <| | DSML | | tool_calls> 和 </| | DSML | | tool_calls>
# 注意: < 和 | 之间有空格，每对 | 之间也有空格
_DSML_TAG_RE = re.compile(r'</?\s*\|\s*\|\s*DSML\s*\|\s*\|[^>]*>', re.IGNORECASE)
# DSML tool_calls 块匹配：捕获整个 <| | DSML | | tool_calls>...</| | DSML | | tool_calls> 块
_DSML_TOOLCALLS_BLOCK_RE = re.compile(
    r'<\s*\|\s*\|\s*DSML\s*\|\s*\|\s*tool_calls\s*>\s*(.*?)\s*</\s*\|\s*\|\s*DSML\s*\|\s*\|\s*tool_calls\s*>',
    re.DOTALL | re.IGNORECASE
)
# DSML invoke 标签：提取工具名和参数
_DSML_INVOKE_RE = re.compile(
    r'<\s*\|\s*\|\s*DSML\s*\|\s*\|\s*invoke\s+name="([^"]+)"\s*>(.*?)</\s*\|\s*\|\s*DSML\s*\|\s*\|\s*invoke\s*>',
    re.DOTALL | re.IGNORECASE
)
# DSML parameter 标签
_DSML_PARAM_RE = re.compile(
    r'<\s*\|\s*\|\s*DSML\s*\|\s*\|\s*parameter\s+name="([^"]+)"(?:\s+string="true")?\s*>(.*?)</\s*\|\s*\|\s*DSML\s*\|\s*\|\s*parameter\s*>',
    re.DOTALL | re.IGNORECASE
)

logger = get_logger(__name__)
router = APIRouter()


def _clean_dsml_tags(text: str) -> str:
    """清理 DeepSeek DSML 标签（模型在 content 字段中输出的内部工具调用标记）。"""
    if not text:
        return text
    return _DSML_TAG_RE.sub('', text).strip()


def _parse_dsml_tool_calls_from_content(content: str) -> List[Dict[str, Any]]:
    """从 content 文本中解析 DSML 格式的工具调用。

    当模型将工具调用输出到 content 字段而非标准 tool_calls 结构时，
    此函数可从中提取工具名称和参数。

    Args:
        content: 可能包含 DSML 标签的文本

    Returns:
        解析出的工具调用列表，每项包含 name 和 arguments
    """
    if not content or '<|' not in content:
        return []

    tool_calls = []
    for block_match in _DSML_TOOLCALLS_BLOCK_RE.finditer(content):
        block_content = block_match.group(1)
        for invoke_match in _DSML_INVOKE_RE.finditer(block_content):
            tool_name = invoke_match.group(1)
            params_xml = invoke_match.group(2)

            arguments = {}
            for param_match in _DSML_PARAM_RE.finditer(params_xml):
                param_name = param_match.group(1)
                param_value = param_match.group(2).strip()
                # 尝试解析为 JSON 类型
                try:
                    arguments[param_name] = json.loads(param_value)
                except (json.JSONDecodeError, ValueError):
                    arguments[param_name] = param_value

            tool_calls.append({
                "name": tool_name,
                "arguments": arguments,
            })

    return tool_calls


class ChatStreamRequest(BaseModel):
    """流式聊天请求体。"""
    message: str
    session_id: int | None = None


def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _sse_data(data) -> str:
    if isinstance(data, str):
        return f"data: {data}\n\n"
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def _call_deepseek_with_tools(messages: list[dict]) -> dict:
    """非流式调用 DeepSeek（带 tools 定义），用于判断是否需要工具调用。"""
    if not is_deepseek_configured():
        raise RuntimeError("DeepSeek API key is not configured")
    return chat_completion(messages, tools=get_active_tool_definitions())


def _execute_tool(name: str, arguments: dict, user_id: int, user_level: str | None = None, trace_id: int | None = None) -> dict:
    """执行单个工具调用。"""
    return tool_execution_kernel.execute(
        name, arguments,
        context=ExecutionContext(user_id=user_id, user_level=user_level,
                                 trace_id=trace_id, mode="stream")
    )


def _build_session_title(user_message: str, max_len: int = 30) -> str | None:
    """以用户第一条消息作为会话标题（取首个非空行并截断，避免长文本与换行）。"""
    if not user_message:
        return None
    first_line = next((line for line in user_message.splitlines() if line.strip()), user_message)
    title = " ".join(first_line.split()).strip()
    if not title:
        return None
    return title if len(title) <= max_len else title[:max_len]


@router.post("/chat/stream")
def chat_stream_endpoint(
    body: ChatStreamRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    _rl: None = Depends(rate_limit("chat")),
):
    """流式对话：Tool Calling + RAG 知识库 + token 级流式 SSE 输出。

    SSE 事件类型:
        event: agent_status  — Agent 处理阶段状态
        event: tool_call      — 工具调用执行
        event: rag_sources    — 知识来源
        event: meta            — trace_id 等元数据
        data: {"content":"..."}  — 回答 token 片段
        data: [DONE]             — 流结束
    """
    user_id = current_user.id
    user_level = get_user_level(user_id)
    message = body.message
    session_id = body.session_id
    request_id = getattr(getattr(request, "state", None), "request_id", None)
    if not request_id:
        request_id = str(uuid.uuid4())
    logger.info("[chat_stream] user_id=%d session=%s request_id=%s message=%s",
                user_id, session_id, request_id, message)

    # ---- 步骤0: 统一输入安全检查（兼容旧版过滤 + PromptGuard v2）----
    from app.security.prompt_guard import PromptGuard
    security = PromptGuard.check_input(message, user_id=user_id)
    if security["blocked"]:
        logger.warning("[chat_stream] BLOCKED injection: user=%d reason=%s", user_id, security["block_reason"])
        def blocked_gen():
            yield _sse_event("error", {"message": f"输入被安全策略拦截: {security['block_reason']}"})
        return StreamingResponse(
            blocked_gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
        )
    if security["warnings"]:
        logger.warning("[chat_stream] security warnings: %s", security["warnings"])
    message = security["sanitized_query"]

    # ---- 步骤0.5: 财务数据采集（仅处理待确认记录的确认/取消/修改指令）----
    try:
        pending = get_pending_capture(user_id)
        normalized = message.strip().lower()
        capture_reply = None
        if pending and normalized in {"确认", "确认保存", "保存", "是", "好的", "yes", "ok"}:
            resolve_capture(user_id, "confirm")
            capture_reply = "已确认并保存财务数据，之后可以随时让我查询或分析。"
        elif pending and normalized in {"取消", "取消保存", "不要", "否", "no"}:
            resolve_capture(user_id, "cancel")
            capture_reply = "已取消保存，本次财务数据未写入数据库。"
        elif pending and (normalized.startswith("修改") or normalized.startswith("更正") or normalized.startswith("改为")):
            records = extract_financial_records_hybrid(message)
            if records:
                update_capture(user_id, records)
                capture_reply = "已更新待确认数据，请回复“确认”保存，或“取消”放弃。"

        if capture_reply is not None:
            logger.info("[chat_stream] financial capture instruction handled: user=%d", user_id)

            def capture_gen():
                yield _sse_event("financial_capture", {"message": capture_reply})
                yield _sse_data({"content": capture_reply})
                yield _sse_data("[DONE]")

            return StreamingResponse(
                capture_gen(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
            )
    except Exception as e:
        # 采集指令处理失败必须降级为普通问答，不得中断回答
        logger.warning("[chat_stream] financial capture instruction failed, degraded to normal chat: %s", e)

    # ---- 步骤1: 验证会话 + 加载历史 ----
    history_messages = None
    if session_id is not None:
        session = get_session(session_id, user_id)
        if session is None:
            def error_gen():
                yield _sse_event("error", {"message": "会话不存在或无权访问"})
            return StreamingResponse(
                error_gen(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
            )

        recent = get_recent_messages(session_id, limit=10)
        history_messages = [
            {"role": m.role, "content": m.content}
            for m in recent
        ]
        save_message(session_id, "user", message)

    # ---- 步骤2: 创建 Trace ----
    trace_id = create_trace(
        user_id=user_id,
        query=message,
        mode="stream",
        session_id=session_id,
        request_id=request_id,
    )
    agent_started_at = time.perf_counter()
    record_system_log(
        category="agent", event_code="agent.request.started",
        message="Agent 请求开始", status="started", severity="info",
        detail={"query_length": len(message or ""), "mode": "stream",
                "history_count": len(history_messages or [])},
        actor_user_id=user_id, tenant_id=current_user.tenant_id,
        resource_type="agent", resource_id="stream", request_id=request_id,
        trace_id=trace_id, session_id=session_id,
    )

    # ---- 步骤3: 构建 RAG 上下文 + Prompt + messages（复用 build_rag_prompt）----
    t0 = time.time()
    rag_ctx = build_rag_prompt(
        user_id=user_id, query=message, history_messages=history_messages,
        request_id=request_id, trace_id=trace_id, session_id=session_id,
        tenant_id=current_user.tenant_id,
    )
    knowledge_chunks = rag_ctx["knowledge_chunks"]
    messages = rag_ctx["messages"]

    if trace_id:
        add_trace_step(trace_id, "rag", step_name="RAG检索",
                       input_data={"query": message},
                       output_data={"chunks": len(knowledge_chunks)})

    # ---- 步骤6: 流式输出 ----
    answer_parts = []

    def generate():
        try:
            # ==== 阶段1: 分析问题 ====
            yield _sse_event("agent_status", {
                "phase": "analyzing",
                "message": "正在分析问题...",
            })

            # ==== 阶段2: 检索知识库 ====
            yield _sse_event("agent_status", {
                "phase": "rag",
                "message": "正在检索知识库...",
            })
            yield _sse_event("agent_status", {
                "phase": "rag",
                "message": f"找到 {len(knowledge_chunks)} 条相关资料",
            })

            # ==== 阶段3: Agent 工具决策（非流式调用） ====
            yield _sse_event("agent_status", {
                "phase": "thinking",
                "message": "正在决策是否需要调用工具...",
            })

            tool_calls_executed = []
            total_tokens = 0

            try:
                decision_resp = _call_deepseek_with_tools(messages)
                choice = decision_resp["choices"][0]
                msg = choice["message"]
                finish_reason = choice.get("finish_reason")
                decision_usage = decision_resp.get("usage", {})
                total_tokens += decision_usage.get("total_tokens", 0)

                # Trace: 决策步骤
                if trace_id:
                    add_trace_step(trace_id, "thinking", step_name="Agent决策",
                                   output_data={"finish_reason": finish_reason,
                                                "has_tool_calls": bool(msg.get("tool_calls"))},
                                   duration_ms=int((time.time() - t0) * 1000))

                # ==== 如果需要工具调用 ====
                # 检查标准 tool_calls 结构
                standard_tool_calls = msg.get("tool_calls", [])
                # 检查 content 中的 DSML 格式工具调用
                content = msg.get("content", "")
                dsml_tool_calls = _parse_dsml_tool_calls_from_content(content) if content else []

                if finish_reason == "tool_calls" or standard_tool_calls or dsml_tool_calls:
                    # 优先使用标准 tool_calls，否则使用 DSML 解析结果
                    if standard_tool_calls:
                        raw_tool_calls = standard_tool_calls
                        logger.info("[chat_stream] Agent decided to call %d tool(s) via standard tool_calls", len(raw_tool_calls))
                        messages.append(msg)  # 将 assistant 消息（含 tool_calls）加入 messages
                    else:
                        # 从 content 中解析出 DSML 工具调用
                        raw_tool_calls = dsml_tool_calls
                        logger.info("[chat_stream] Agent decided to call %d tool(s) via DSML in content", len(raw_tool_calls))
                        # 构造 assistant 消息（不含 tool_calls，但包含 content）
                        messages.append(msg)

                    for tc in raw_tool_calls:
                        # 兼容标准 tool_calls 和 DSML 解析结果
                        if "function" in tc:
                            # 标准 tool_calls 格式
                            tool_name = tc["function"]["name"]
                            try:
                                tool_args = json.loads(tc["function"]["arguments"])
                            except json.JSONDecodeError:
                                tool_args = {}
                            tc_id = tc.get("id", f"call_{uuid.uuid4().hex[:8]}")
                        else:
                            # DSML 解析结果格式
                            tool_name = tc["name"]
                            tool_args = tc["arguments"]
                            tc_id = f"dsml_{uuid.uuid4().hex[:8]}"

                        # 发送 tool_call SSE 事件
                        yield _sse_event("agent_status", {
                            "phase": "tool",
                            "message": f"正在调用 {tool_name}...",
                            "tool_name": tool_name,
                            "tool_args": tool_args,
                        })

                        # 执行工具
                        t_tool_start = time.time()
                        tool_result = _execute_tool(tool_name, tool_args, user_id, user_level=user_level, trace_id=trace_id)
                        t_tool_ms = int((time.time() - t_tool_start) * 1000)

                        tool_calls_executed.append({
                            "name": tool_name,
                            "args": tool_args,
                            "result": tool_result,
                        })

                        # 发送 tool_call 结果 SSE
                        yield _sse_event("tool_call", {
                            "tool_name": tool_name,
                            "tool_args": tool_args,
                            "result": tool_result,
                            "duration_ms": t_tool_ms,
                        })

                        # 将工具结果加入 messages
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc_id,
                            "content": json.dumps(tool_result, ensure_ascii=False),
                        })

                    logger.info("[chat_stream] all tools executed: %d", len(tool_calls_executed))

                else:
                    # 不需要工具，直接使用决策响应中的回答
                    direct_answer = msg.get("content", "")
                    if direct_answer:
                        # 过滤 DSML 标签
                        direct_answer = _clean_dsml_tags(direct_answer)
                        if direct_answer:
                            # 直接发送回答（分块模拟流式）
                            chunk_size = 20
                            for i in range(0, len(direct_answer), chunk_size):
                                chunk = direct_answer[i:i + chunk_size]
                                answer_parts.append(chunk)
                                yield _sse_data({"content": chunk})

                        # The direct-answer branch also needs to expose Trace ID
                        # so the client can submit feedback for this response.
                        hint = capture_hint_for_message(user_id, message)
                        if hint:
                            answer_parts.append(hint)
                            yield _sse_data({"content": hint})
                        yield _sse_event("meta", {"trace_id": trace_id})
                        yield _sse_data("[DONE]")

                        # 发送 RAG 来源
                        rag_sources = [
                            {
                                "document_name": c.get("document_name", ""),
                                "content": c["content"][:300],
                                "score": round(c["score"], 4),
                                "category": c.get("metadata", {}).get("category", ""),
                            }
                            for c in knowledge_chunks
                        ]
                        yield _sse_event("rag_sources", {"sources": rag_sources})

                        # 保存和记录
                        full_answer = "".join(answer_parts)
                        _finalize(
                            full_answer, message, session_id, user_id, request_id,
                            trace_id, t0, total_tokens, tool_calls_executed,
                            knowledge_chunks, decision_usage
                        )

                        # 以用户第一条消息命名会话（仅第一条消息时）
                        if session_id is not None:
                            try:
                                if count_messages(session_id) <= 2:
                                    new_title = _build_session_title(message)
                                    if new_title:
                                        update_session_title(session_id, new_title)
                                        yield _sse_event("session_title", {"session_id": session_id, "title": new_title})
                            except Exception as e:
                                logger.warning("[chat_stream] auto title failed: %s", e)
                        return

            except Exception as e:
                logger.error("[chat_stream] tool decision failed: %s, falling back to direct stream", e)
                # 降级：直接流式输出（不带工具）

            # ==== 阶段4: 流式生成最终回答 ====
            yield _sse_event("agent_status", {
                "phase": "generating",
                "message": "正在生成回答...",
            })

            # 发送 trace_id
            yield _sse_event("meta", {"trace_id": trace_id})

            # 调用流式 API（此时 messages 可能包含工具结果）
            gen, usage_info = chat_stream(messages)
            raw_answer_parts = []
            for token in gen:
                raw_answer_parts.append(token)
                # 实时输出（带 DSML 过滤）
                cleaned = _clean_dsml_tags(token)
                if cleaned:
                    answer_parts.append(cleaned)
                    yield _sse_data({"content": cleaned})

            # 如果过滤后回答为空（模型只输出了 DSML 标签），重试一次
            full_answer = "".join(answer_parts)
            raw_full = "".join(raw_answer_parts)
            if not full_answer.strip() and tool_calls_executed:
                logger.warning("[chat_stream] answer empty after DSML cleanup, retrying with explicit instruction")
                # 追加一条提示，要求模型用自然语言回答
                messages.append({
                    "role": "user",
                    "content": "请根据以上工具返回的结果，用中文自然语言回答用户的问题。不要输出任何标签或标记。"
                })
                gen2, usage_info2 = chat_stream(messages)
                for token in gen2:
                    cleaned = _clean_dsml_tags(token)
                    if cleaned:
                        answer_parts.append(cleaned)
                        yield _sse_data({"content": cleaned})
                usage_info.update(usage_info2)

            hint = capture_hint_for_message(user_id, message)
            if hint:
                answer_parts.append(hint)
                yield _sse_data({"content": hint})

            yield _sse_data("[DONE]")

            # ==== 发送 RAG 来源信息 ====
            rag_sources = [
                {
                    "document_name": c.get("document_name", ""),
                    "content": c["content"][:300],
                    "score": round(c["score"], 4),
                    "category": c.get("metadata", {}).get("category", ""),
                }
                for c in knowledge_chunks
            ]
            yield _sse_event("rag_sources", {"sources": rag_sources})

            full_answer = "".join(answer_parts)

            # 如果最终回答仍为空，生成兜底回答
            if not full_answer.strip() and tool_calls_executed:
                tool_names = ", ".join(t["name"] for t in tool_calls_executed)
                full_answer = f"已调用工具 {tool_names} 完成查询，但暂时无法生成详细回答，请稍后重试。"
                answer_parts.append(full_answer)

            _finalize(
                full_answer, message, session_id, user_id, request_id,
                trace_id, t0, total_tokens + usage_info.get("total_tokens", 0),
                tool_calls_executed, knowledge_chunks, usage_info
            )

            # 以用户第一条消息命名会话（仅第一条消息时）
            if session_id is not None:
                try:
                    if count_messages(session_id) <= 2:
                        new_title = _build_session_title(message)
                        if new_title:
                            update_session_title(session_id, new_title)
                            yield _sse_event("session_title", {"session_id": session_id, "title": new_title})
                except Exception as e:
                    logger.warning("[chat_stream] auto title failed: %s", e)

        except Exception as e:
            logger.error("[chat_stream] error: request_id=%s error=%s", request_id, e)
            if trace_id:
                finish_trace(trace_id, total_tokens=0, status="failed")
            is_timeout = isinstance(e, (TimeoutError, requests.Timeout))
            record_system_log(
                category="agent",
                event_code="agent.request.timeout" if is_timeout else "agent.request.failed",
                message="Agent 请求超时" if is_timeout else "Agent 请求失败",
                status="timeout" if is_timeout else "failed", severity="error",
                detail={"query_length": len(message or ""), "mode": "stream",
                        "error_summary": str(e)[:300]},
                actor_user_id=user_id, tenant_id=current_user.tenant_id,
                resource_type="agent", resource_id="stream", request_id=request_id,
                trace_id=trace_id, session_id=session_id,
                duration_ms=int((time.perf_counter() - agent_started_at) * 1000),
                error_code=type(e).__name__,
            )
            yield _sse_event("error", {"message": str(e)})

    def _finalize(answer, original_message, sess_id, uid, req_id, tid,
                  start_time, tokens, tool_calls, k_chunks, usage_info):
        """保存回答、记录 Trace、保存历史。"""
        security_result = PromptGuard.check_output(answer, query=original_message, user_id=uid)
        safe_answer = security_result.get("sanitized_answer", answer)
        if security_result.get("blocked"):
            safe_answer = "抱歉，回答因安全原因被拦截。"

        if sess_id is not None:
            try:
                save_message(sess_id, "assistant", safe_answer)
            except Exception as e:
                logger.error("[chat_stream] save assistant failed: %s", e)

        usage = {
            "prompt_tokens": usage_info.get("prompt_tokens", 0),
            "completion_tokens": usage_info.get("completion_tokens", 0),
            "total_tokens": tokens,
        }
        save_usage(
            user_id=uid,
            request_id=req_id,
            model=settings.DEEPSEEK_MODEL,
            usage=usage,
            api_type="stream",
        )

        elapsed_ms = int((time.time() - start_time) * 1000)
        if tid:
            add_trace_step(tid, "generation", step_name="LLM生成",
                           output_data={"answer": safe_answer[:500],
                                        "tool_calls": len(tool_calls)},
                           duration_ms=elapsed_ms)
            finish_trace(tid, total_tokens=tokens, status="success")

        # 触发异步评测
        if tid:
            try:
                from app.tasks.async_tasks import async_evaluate_trace
                async_evaluate_trace.delay(task_id=0, user_id=uid, trace_id=tid)
                logger.info("[chat_stream] evaluation triggered: trace=%d", tid)
            except Exception as e:
                logger.warning("[chat_stream] evaluation trigger failed: %s", e)

        # 记忆提取
        try:
            extract_result = extract_memory(original_message)
            if extract_result["should_remember"]:
                add_memory(
                    user_id=uid,
                    content=extract_result["content"],
                    memory_type=extract_result["memory_type"],
                )
        except Exception as e:
            logger.warning("[chat_stream] memory extraction failed: %s", e)

        # 保存 ChatHistory
        db = None
        try:
            db = SessionLocal()
            history = ChatHistory(
                user_id_fk=uid,
                message=original_message,
                answer=safe_answer,
            )
            db.add(history)
            db.commit()
        except Exception as e:
            logger.error("[chat_stream] save chat history failed: %s", e)
        finally:
            if db is not None:
                db.close()

        logger.info("[chat_stream] done: request_id=%s tokens=%d trace_id=%s tools=%d",
                    req_id, tokens, tid, len(tool_calls))
        record_system_log(
            category="agent", event_code="agent.request.completed",
            message="Agent 请求完成", status="success", severity="info",
            detail={"query_length": len(original_message or ""), "mode": "stream",
                    "tool_call_count": len(tool_calls), "total_tokens": tokens},
            actor_user_id=uid, tenant_id=current_user.tenant_id,
            resource_type="agent", resource_id="stream", request_id=req_id,
            trace_id=tid, session_id=sess_id,
            duration_ms=int((time.perf_counter() - agent_started_at) * 1000),
        )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
