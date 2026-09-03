"""DeepSeek API 调用封装。

非流式：
    content, usage = chat_with_deepseek(messages=[...])

流式调用：
    gen, usage_info = chat_stream(messages)
    for chunk in gen:
        print(chunk, end="", flush=True)
    # usage_info 在生成器耗尽后自动填充
"""
import json
from typing import Generator, Optional, Tuple

import requests

from app.core.config import settings
from app.core.logger import get_logger

logger = get_logger(__name__)


def is_deepseek_configured() -> bool:
    """Return whether the configured key looks usable.

    Empty/example keys should be rejected before making a network request;
    otherwise a fresh local install waits on a guaranteed 401 response.
    """
    key = (settings.DEEPSEEK_API_KEY or "").strip().lower()
    if not key:
        return False
    return not any(marker in key for marker in ("your-", "placeholder", "change-me", "changeme"))


def _offline_answer(messages: list[dict]) -> str:
    """Small deterministic fallback for local demos without an API key."""
    query = ""
    for item in reversed(messages):
        if item.get("role") == "user":
            query = str(item.get("content", ""))
            break
    if "指数基金" in query or "基金" in query:
        topic = "指数基金通常以跟踪某个指数为目标，通过分散持仓降低单一公司的影响。它仍会受到市场波动、跟踪误差、流动性和费用影响，过去收益不代表未来表现。"
    elif any(word in query for word in ("收益", "复利", "投入")):
        topic = "收益测算取决于本金、定期投入、期限、费用和假设收益率。建议同时比较保守、中性和积极情景，并把通胀与本金损失可能性纳入考虑。"
    elif any(word in query for word in ("风险", "下跌", "配置")):
        topic = "资产配置应先匹配目标期限和风险承受能力，再考虑分散化与流动性。短期需要使用的资金不宜承担过高波动，任何方案都应设置风险边界和复盘周期。"
    else:
        topic = "我可以帮助你理解基金、风险、资产配置和收益测算。为了给出更贴合的解释，请补充你的目标、期限、可投入金额和风险承受能力。"
    return f"（离线演示模式）{topic}\n\n风险提示：当前未连接有效的 DeepSeek API 密钥，以上内容仅用于本地演示，不构成投资建议。"


def _post_chat_completions(payload: dict, stream: bool = False, timeout=None) -> requests.Response:
    """唯一的 DeepSeek HTTP 出口，所有请求统一走这里。

    封装 Authorization / Content-Type 头、系统代理禁用、超时等公共参数，
    避免多处各自拼 headers/proxies/timeout 造成不一致。
    """
    return requests.post(
        f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        # 禁用系统代理，避免公司/校园网代理导致 SSLError
        proxies={"http": None, "https": None},
        timeout=timeout if timeout is not None else (10.0, 60.0),
        stream=stream,
    )


def chat_completion(
    messages: list[dict],
    *,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
    tools: Optional[list[dict]] = None,
    timeout=None,
) -> dict:
    """通用非流式调用，返回完整响应 JSON（choices/message/usage）。

    与 chat_with_deepseek 的区别：不做 offline fallback，支持 tools /
    temperature / max_tokens 等自定义参数，供 Agent 工具决策、会话标题
    生成、评测等场景复用。错误由调用方自行处理。
    """
    payload: dict = {"model": settings.DEEPSEEK_MODEL, "messages": messages}
    if temperature is not None:
        payload["temperature"] = temperature
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if tools is not None:
        payload["tools"] = tools

    logger.info(
        "[deepseek] completion start: model=%s messages_count=%d tools=%s",
        settings.DEEPSEEK_MODEL,
        len(messages),
        bool(tools),
    )
    response = _post_chat_completions(payload, stream=False, timeout=timeout)
    response.raise_for_status()
    result = response.json()
    logger.info(
        "[deepseek] completion success: model=%s tokens=%s",
        settings.DEEPSEEK_MODEL,
        result.get("usage", {}),
    )
    return result


def chat_with_deepseek(
    message: Optional[str] = None,
    messages: Optional[list[dict]] = None,
) -> Tuple[str, dict]:
    """调用 DeepSeek Chat API，返回 (AI 文本回复, usage_dict)。

    Args:
        message:  单条用户消息（向后兼容，内部转为 messages 格式）
        messages: OpenAI 格式消息列表，优先级高于 message

    Returns:
        (AI 回复文本, usage 字典含 prompt_tokens/completion_tokens/total_tokens)
    """
    # ---- 构建 messages 列表 ----
    if messages is not None:
        msg_list = messages
    elif message is not None:
        msg_list = [{"role": "user", "content": message}]
    else:
        raise ValueError("必须提供 message 或 messages 参数")

    # ---- 构建请求体 ----
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": msg_list,
    }

    logger.info(
        "[deepseek] request start: model=%s messages_count=%d",
        settings.DEEPSEEK_MODEL,
        len(msg_list),
    )

    # ---- 发送请求 ----
    if not is_deepseek_configured():
        logger.warning("[deepseek] API key is empty or an example value")
        return _offline_answer(msg_list), {"fallback": True, "total_tokens": 0}
    try:
        response = _post_chat_completions(payload, stream=False)
        response.raise_for_status()
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 401:
            logger.warning("[deepseek] API key rejected; using offline fallback")
            return _offline_answer(msg_list), {"fallback": True, "total_tokens": 0}
        logger.error("[deepseek] request failed: model=%s error=%s", settings.DEEPSEEK_MODEL, e)
        raise
    except requests.RequestException as e:
        logger.error("[deepseek] request failed: model=%s error=%s", settings.DEEPSEEK_MODEL, e)
        raise

    result = response.json()
    content = result["choices"][0]["message"]["content"]
    usage = result.get("usage", {})
    logger.info(
        "[deepseek] request success: model=%s tokens=%s",
        settings.DEEPSEEK_MODEL,
        usage,
    )
    return content, usage


def chat_stream(messages: list[dict]) -> Tuple[Generator[str, None, None], dict]:
    """流式调用 DeepSeek Chat API。

    返回 (generator, usage_info) 元组：
    - generator: 逐个 yield 文本增量
    - usage_info: 共享字典，生成器耗尽后自动填充 prompt/completion/total_tokens

    用法:
        gen, usage_info = chat_stream(messages)
        for chunk in gen:
            ...
        # 此时 usage_info 已填充
        print(usage_info)  # {"prompt_tokens": 10, ...}

    Args:
        messages: OpenAI 格式消息列表
    """
    usage_info: dict = {}  # 共享可变字典，生成器会在最后填充

    def generate():
        nonlocal usage_info
        payload = {
            "model": settings.DEEPSEEK_MODEL,
            "messages": messages,
            "stream": True,
        }

        logger.info(
            "[deepseek] stream start: model=%s messages_count=%d",
            settings.DEEPSEEK_MODEL,
            len(messages),
        )

        if not is_deepseek_configured():
            logger.warning("[deepseek] API key is empty or an example value; using offline fallback")
            fallback = _offline_answer(messages)
            usage_info.update({"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "fallback": True})
            for start in range(0, len(fallback), 20):
                yield fallback[start:start + 20]
            return

        try:
            response = _post_chat_completions(payload, stream=True)
            response.raise_for_status()
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 401:
                logger.warning("[deepseek] API key rejected; using offline fallback")
                fallback = _offline_answer(messages)
                usage_info.update({"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "fallback": True})
                for start in range(0, len(fallback), 20):
                    yield fallback[start:start + 20]
                return
            logger.error(
                "[deepseek] stream failed: model=%s error=%s",
                settings.DEEPSEEK_MODEL,
                e,
            )
            raise
        except requests.RequestException as e:
            logger.error(
                "[deepseek] stream failed: model=%s error=%s",
                settings.DEEPSEEK_MODEL,
                e,
            )
            raise

        for line in response.iter_lines():
            if not line:
                continue
            line_str = line.decode("utf-8") if isinstance(line, bytes) else line
            if not line_str.startswith("data: "):
                continue

            data_str = line_str[6:]
            if data_str == "[DONE]":
                break

            try:
                data = json.loads(data_str)
                delta = data.get("choices", [{}])[0].get("delta", {}).get("content", "")
                if delta:
                    yield delta
                # 捕获 usage（流式最后一个 chunk 包含 usage）
                if "usage" in data and data["usage"]:
                    u = data["usage"]
                    usage_info["prompt_tokens"] = u.get("prompt_tokens", 0)
                    usage_info["completion_tokens"] = u.get("completion_tokens", 0)
                    usage_info["total_tokens"] = u.get("total_tokens", 0)
            except json.JSONDecodeError:
                continue

        logger.info("[deepseek] stream end: model=%s", settings.DEEPSEEK_MODEL)

    return generate(), usage_info
