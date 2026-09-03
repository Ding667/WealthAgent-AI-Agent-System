"""Direct/Stream 共用的 Tool Calling 循环。"""
from __future__ import annotations

import json
from typing import Callable

from app.services.tools.execution_kernel import tool_execution_kernel
from app.services.tools.execution_context import ExecutionContext


def run_tool_calling_loop(
    messages: list[dict],
    llm_call: Callable[[list[dict]], dict],
    *,
    user_id: int,
    user_level: str | None = None,
    trace_id: int | None = None,
    mode: str = "direct",
    max_rounds: int = 4,
    max_calls: int = 12,
) -> dict:
    """执行多轮 Function Calling，返回最终 LLM 响应和工具调用明细。

    ``llm_call`` 由调用方提供，以便 Direct/Stream 复用循环但保留各自的
    DeepSeek 请求配置。Tool 的实际执行始终委托给 ToolExecutionKernel。
    """
    working = list(messages)
    tool_calls: list[dict] = []
    usage: dict = {}
    seen: set[tuple[str, str]] = set()
    call_count = 0
    response: dict = {"choices": [{"message": {"content": ""}}]}

    for _ in range(max(1, max_rounds)):
        response = llm_call(working)
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage[key] = usage.get(key, 0) + response.get("usage", {}).get(key, 0)

        message = response["choices"][0]["message"]
        raw_calls = message.get("tool_calls") or []
        if response["choices"][0].get("finish_reason") != "tool_calls" and not raw_calls:
            return {"response": response, "messages": working, "tool_calls": tool_calls, "usage": usage}
        if not raw_calls or call_count >= max_calls:
            break

        working.append(message)
        for call in raw_calls[: max_calls - call_count]:
            name = call["function"]["name"]
            try:
                args = json.loads(call["function"].get("arguments", "{}"))
                args = args if isinstance(args, dict) else {}
            except (TypeError, json.JSONDecodeError):
                args = {}
            args["user_id"] = user_id
            key = (name, json.dumps(args, ensure_ascii=False, sort_keys=True, default=str))
            if key in seen:
                result = {"error": "检测到重复工具调用，已停止该调用以避免循环。"}
            else:
                seen.add(key)
                result = tool_execution_kernel.execute(
                    name, args,
                    context=ExecutionContext(user_id=user_id, user_level=user_level,
                                             trace_id=trace_id, mode=mode),
                )
            tool_calls.append({"name": name, "args": args, "result": result})
            call_count += 1
            working.append({
                "role": "tool",
                "tool_call_id": call.get("id", f"call_{call_count}"),
                "content": json.dumps(result, ensure_ascii=False),
            })
    return {
        "response": response,
        "messages": working,
        "tool_calls": tool_calls,
        "usage": usage,
        "limit_reached": True,
    }
