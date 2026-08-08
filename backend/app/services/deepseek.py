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
    try:
        response = requests.post(
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            # 禁用系统代理，避免公司/校园网代理导致 SSLError
            proxies={"http": None, "https": None},
            timeout=(10.0, 60.0),
        )
        response.raise_for_status()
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
                stream=True,
            )
            response.raise_for_status()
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
