"""Agent Reflection 服务：对 Agent 回答进行质量评估与自动修正。

调用 DeepSeek 评估答案质量，识别金融幻觉、遗漏风险信息等问题。
"""
import json
import re

import requests

from app.core.config import settings
from app.core.logger import get_logger
from app.services.prompt_service import DEFAULT_PROMPTS, get_active_prompt

logger = get_logger(__name__)


def _call_deepseek_reflection(messages: list[dict]) -> str:
    """调用 DeepSeek 获取反思评估结果。"""
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": 0.1,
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
        logger.info("[reflection] usage: tokens=%s", usage.get("total_tokens", "?"))
        return content.strip(), usage
    except requests.RequestException as e:
        logger.error("[reflection] deepseek request failed: %s", e)
        raise


def _parse_reflection(raw: str) -> dict:
    """从 DeepSeek 响应中提取 JSON 评估结果。

    Returns:
        {score, approved, reason, suggestions} 或降级默认值
    """
    # 尝试提取 ```json ... ``` 代码块
    code_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', raw)
    if code_match:
        raw = code_match.group(1).strip()

    try:
        result = json.loads(raw)
        if not isinstance(result, dict):
            logger.warning("[reflection] result is not a dict: %s", type(result))
            return {"score": 5, "approved": True, "reason": "解析格式异常，默认通过", "suggestions": ""}

        # 标准化字段
        return {
            "score": int(result.get("score", 5)),
            "approved": bool(result.get("approved", True)),
            "reason": str(result.get("reason", "")),
            "suggestions": str(result.get("suggestions", "")),
        }
    except (json.JSONDecodeError, ValueError, TypeError) as e:
        logger.warning("[reflection] JSON parse failed: %s raw=%s", e, raw[:200])
        return {
            "score": 5,
            "approved": True,
            "reason": f"评估解析失败: {e}，默认通过",
            "suggestions": "",
        }


def reflect_answer(
    query: str,
    answer: str,
    tool_results: list[dict] | None = None,
    context: str = "",
) -> dict:
    """对 Agent 回答进行质量评估。

    Args:
        query:        用户问题
        answer:       Agent 生成的回答
        tool_results: 工具执行结果 [{step, action, args, result}, ...]
        context:      RAG + Memory 上下文摘要

    Returns:
        {
            score: int,        # 0-10
            approved: bool,    # 是否通过
            reason: str,       # 评价原因
            suggestions: str,  # 修改建议
            usage: dict,       # token 用量
        }
    """
    # 构建工具结果文本
    tool_results_text = "（无工具调用）"
    if tool_results:
        parts = []
        for sr in tool_results:
            result_preview = json.dumps(sr.get("result", {}), ensure_ascii=False)
            if len(result_preview) > 300:
                result_preview = result_preview[:300] + "..."
            parts.append(
                f"[{sr.get('action', '?')}] {result_preview}"
            )
        tool_results_text = "\n".join(parts)

    user_message = f"""## 用户问题
{query}

## AI回答
{answer}

## 工具结果
{tool_results_text}

## 上下文
{context if context else "（无额外上下文）"}

请对以上AI回答进行评估。"""

    messages = [
        {"role": "system", "content": get_active_prompt("reflection") or DEFAULT_PROMPTS["reflection"]},
        {"role": "user", "content": user_message},
    ]

    logger.info("[reflection] evaluating answer: query=%s answer_len=%d",
                query[:40], len(answer))

    try:
        raw, usage = _call_deepseek_reflection(messages)
        logger.info("[reflection] raw response: %s", raw[:200])
        result = _parse_reflection(raw)
        result["usage"] = usage
        logger.info("[reflection] score=%d approved=%s reason=%s",
                    result["score"], result["approved"], result["reason"][:60])
        return result
    except Exception as e:
        logger.error("[reflection] evaluation failed: %s", e)
        return {
            "score": 5,
            "approved": True,
            "reason": f"评估过程异常: {e}，默认通过",
            "suggestions": "",
            "usage": {},
        }


def should_reflect(query: str, answer: str, has_tool_calls: bool) -> bool:
    """判断是否需要对回答进行反思评估。

    跳过条件（节省 token）：
    - 简单闲聊（无工具调用 + 短回答）
    - 回答太短（< 20 字符）

    Returns:
        True 表示需要反思
    """
    if not has_tool_calls and len(answer) < 100:
        # 无工具调用 + 回答短 → 简单对话，跳过
        logger.info("[reflection] skip: simple chat (no tools, answer_len=%d)", len(answer))
        return False
    if len(answer) < 20:
        logger.info("[reflection] skip: answer too short (%d chars)", len(answer))
        return False
    return True
