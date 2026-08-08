"""Agent Planning 任务规划服务。

根据用户问题，调用 DeepSeek 生成多步骤任务计划（含工具调用顺序和参数）。
"""
import json
import re

import requests

from app.core.config import settings
from app.core.logger import get_logger
from app.services.prompt_service import DEFAULT_PROMPTS, get_active_prompt

logger = get_logger(__name__)


def _call_deepseek_for_plan(messages: list[dict]) -> str:
    """调用 DeepSeek 获取规划响应。"""
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": 0.1,   # 低温度确保稳定输出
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
        logger.info("[planner] usage: %s", usage)
        return content.strip()
    except requests.RequestException as e:
        logger.error("[planner] deepseek request failed: %s", e)
        raise


def _build_tools_description() -> str:
    """构建工具描述文本（供 Planner 使用）。"""
    from app.services.tools import tool_manager
    schemas = tool_manager.get_planner_schemas()
    lines = []
    for s in schemas:
        lines.append(f"- **{s['action']}**: {s['description']}")
        for k, v in s.get("params", {}).items():
            lines.append(f"    - {k}: {v}")
    return "\n".join(lines)


def _parse_plan(raw: str) -> list[dict] | None:
    """从 DeepSeek 响应中提取 JSON 计划。

    兼容 ```json ... ``` 包裹和纯 JSON 两种情况。
    Returns None 表示解析失败。
    """
    # 尝试提取 ```json ... ``` 代码块
    code_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', raw)
    if code_match:
        raw = code_match.group(1).strip()

    try:
        plan = json.loads(raw)
        if not isinstance(plan, list):
            logger.warning("[planner] result is not a list: %s", type(plan))
            return None
        # 清理：去掉额外字段，保留 step/action/args
        cleaned = []
        for item in plan:
            if not isinstance(item, dict):
                continue
            cleaned.append({
                "step": item.get("step", len(cleaned) + 1),
                "action": item.get("action", ""),
                "args": item.get("args", {}),
            })
        return cleaned
    except json.JSONDecodeError as e:
        logger.warning("[planner] JSON parse failed: %s raw=%s", e, raw[:200])
        return None


def plan_task(query: str) -> list[dict]:
    """根据用户问题生成任务计划。

    Args:
        query: 用户问题

    Returns:
        计划步骤列表，每项 {"step": int, "action": str, "args": dict}
        简单问题或解析失败时返回空列表 []
    """
    tools_desc = _build_tools_description()
    user_message = f"""## 可用工具

{tools_desc}

## 用户问题

{query}

请生成执行计划。"""

    messages = [
        {"role": "system", "content": get_active_prompt("planner") or DEFAULT_PROMPTS["planner"]},
        {"role": "user", "content": user_message},
    ]

    logger.info("[planner] planning: query=%s", query[:60])

    try:
        raw = _call_deepseek_for_plan(messages)
        logger.info("[planner] raw response: %s", raw[:300])
        plan = _parse_plan(raw)
        if plan is None:
            logger.warning("[planner] parse failed, returning empty plan")
            return []
        logger.info("[planner] generated %d step(s)", len(plan))
        return plan
    except Exception as e:
        logger.error("[planner] planning failed: %s", e)
        return []
