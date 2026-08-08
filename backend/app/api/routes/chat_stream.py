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

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.rag_service import build_context
from app.services.deepseek import chat_stream
from app.services.usage_service import save_usage
from app.services.conversation_service import (
    get_session,
    get_recent_messages,
    save_message,
)
from app.services.prompt_service import DEFAULT_PROMPTS, get_active_prompt
from app.services.trace_service import create_trace, add_trace_step, finish_trace
from app.services.memory_extractor import extract_memory
from app.services.memory_service import add_memory
from app.services.security_service import sanitize_input, sanitize_output
from app.services.tools import tool_manager, TOOL_DEFINITIONS
from app.services.security_service import check_tool_permission
from app.db.database import SessionLocal
from app.db.models import User, ChatHistory
from app.core.config import settings
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.security.rate_limiter import rate_limit
import requests

logger = get_logger(__name__)
router = APIRouter()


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
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "tools": TOOL_DEFINITIONS,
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
    return response.json()


def _execute_tool(name: str, arguments: dict, user_id: int, user_level: str = "basic") -> dict:
    """执行单个工具调用。"""
    if not check_tool_permission(user_level, name):
        return {"error": f"权限不足: 当前等级 {user_level} 无法使用工具 {name}"}

    arguments["user_id"] = user_id
    return tool_manager.execute(name, **arguments)


@router.post("/chat/stream")
def chat_stream_endpoint(
    body: ChatStreamRequest,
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
    message = body.message
    session_id = body.session_id
    request_id = str(uuid.uuid4())
    logger.info("[chat_stream] user_id=%d session=%s request_id=%s message=%s",
                user_id, session_id, request_id, message)

    # ---- 步骤0: 输入安全检查 ----
    security = sanitize_input(message)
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

    # ---- 步骤3: 构建 RAG 上下文 ----
    t0 = time.time()
    rag = build_context(user_id=user_id, query=message)

    if rag["memory_context"]:
        memory_block = "\n".join(f"- {t}" for t in rag["memory_context"])
    else:
        memory_block = "（暂无）"

    knowledge_chunks = [c for c in rag["knowledge_context"] if c["score"] > 0.5]
    if knowledge_chunks:
        knowledge_block = "\n".join(
            f"- [{c['score']:.2f}] {c['content']}" for c in knowledge_chunks
        )
    else:
        knowledge_block = "（暂无相关参考）"

    if trace_id:
        add_trace_step(trace_id, "rag", step_name="RAG检索",
                       input_data={"query": message},
                       output_data={"chunks": len(knowledge_chunks)})

    # ---- 步骤4: 构造 Agent System Prompt ----
    agent_tool_prompt = get_active_prompt("agent_tool") or DEFAULT_PROMPTS["agent_tool"]["system_prompt"]
    system_prompt = f"""{agent_tool_prompt}

## 回答规则（严格遵守）

### 知识库优先
- **必须优先参考**下方的「知识库参考」来提供专业知识，确保回答有据可依
- 回答中引用的概念、数据、方法必须来源于知识库，不得凭空编造

### 工具使用
- 当用户描述自身投资情况（年龄、期限、偏好）时，调用 risk_analysis 工具
- 当用户提供资产配置比例时，调用 portfolio_analysis 工具
- 当需要查询金融概念或专业知识时，调用 knowledge_search 工具
- 获取工具结果后，用自然语言向用户解释
- 工具结果优先于猜测

### 无法回答时
- 如果知识库和工具都无法回答，请明确告知用户："抱歉，知识库中暂无相关信息，建议咨询专业投资顾问"
- **严禁编造任何金融数据、概念或建议**

### 回答格式
- 用中文回复，分点说明，简洁准确
- 区分知识解释和投资建议：知识库内容仅用于解释概念和分析方法，不构成投资建议
- 如涉及投资建议，必须在末尾添加风险提示

### 禁止行为
- **禁止编造金融数据**：所有数据必须来自工具结果或知识库参考
- **禁止猜测**：不确定时明确说明，不要猜测
- **禁止以知识库内容充当投资建议**：知识库只提供知识参考，不提供投资决策
"""

    user_content = (
        f"## 用户长期信息\n{memory_block}\n\n"
        f"## 知识库参考\n{knowledge_block}\n\n"
        f"## 用户问题\n{message}"
    )

    # ---- 步骤5: 构建 messages 列表 ----
    messages = [{"role": "system", "content": system_prompt}]
    if history_messages:
        messages.append({
            "role": "system",
            "content": "以下是之前的历史对话，请参考历史上下文理解用户当前问题：",
        })
        messages.extend(history_messages)
    messages.append({"role": "user", "content": user_content})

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
                if finish_reason == "tool_calls" or msg.get("tool_calls"):
                    raw_tool_calls = msg.get("tool_calls", [])
                    logger.info("[chat_stream] Agent decided to call %d tool(s)", len(raw_tool_calls))

                    messages.append(msg)  # 将 assistant 消息（含 tool_calls）加入 messages

                    for tc in raw_tool_calls:
                        tool_name = tc["function"]["name"]
                        try:
                            tool_args = json.loads(tc["function"]["arguments"])
                        except json.JSONDecodeError:
                            tool_args = {}

                        # 发送 tool_call SSE 事件
                        yield _sse_event("agent_status", {
                            "phase": "tool",
                            "message": f"正在调用 {tool_name}...",
                            "tool_name": tool_name,
                            "tool_args": tool_args,
                        })

                        # 执行工具
                        t_tool_start = time.time()
                        tool_result = _execute_tool(tool_name, tool_args, user_id)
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

                        # Trace: 工具执行步骤
                        if trace_id:
                            add_trace_step(trace_id, "tool", step_name=tool_name,
                                           input_data=tool_args,
                                           output_data={"result_keys": list(tool_result.keys()) if isinstance(tool_result, dict) else []},
                                           duration_ms=t_tool_ms)

                        # 将工具结果加入 messages
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": json.dumps(tool_result, ensure_ascii=False),
                        })

                    logger.info("[chat_stream] all tools executed: %d", len(tool_calls_executed))

                else:
                    # 不需要工具，直接使用决策响应中的回答
                    direct_answer = msg.get("content", "")
                    if direct_answer:
                        # 直接发送回答（分块模拟流式）
                        chunk_size = 20
                        for i in range(0, len(direct_answer), chunk_size):
                            chunk = direct_answer[i:i + chunk_size]
                            answer_parts.append(chunk)
                            yield _sse_data({"content": chunk})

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
                        full_answer = direct_answer
                        _finalize(
                            full_answer, message, session_id, user_id, request_id,
                            trace_id, t0, total_tokens, tool_calls_executed,
                            knowledge_chunks, decision_usage
                        )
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
            for token in gen:
                answer_parts.append(token)
                yield _sse_data({"content": token})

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

            _finalize(
                full_answer, message, session_id, user_id, request_id,
                trace_id, t0, total_tokens + usage_info.get("total_tokens", 0),
                tool_calls_executed, knowledge_chunks, usage_info
            )

        except Exception as e:
            logger.error("[chat_stream] error: request_id=%s error=%s", request_id, e)
            if trace_id:
                finish_trace(trace_id, total_tokens=0, status="failed")
            yield _sse_event("error", {"message": str(e)})

    def _finalize(answer, original_message, sess_id, uid, req_id, tid,
                  start_time, tokens, tool_calls, k_chunks, usage_info):
        """保存回答、记录 Trace、保存历史。"""
        safe_answer, redacted = sanitize_output(answer)
        if redacted > 0:
            logger.warning("[chat_stream] output filtered: %d sensitive items removed", redacted)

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

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
