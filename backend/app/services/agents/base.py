"""Multi-Agent 基类：定义所有专项 Agent 的统一接口。

每个 Agent 负责一个明确的子任务，接收上游输出，产出结构化结果。
"""
from abc import ABC, abstractmethod

import requests

from app.core.config import settings
from app.core.logger import get_logger

logger = get_logger(__name__)


class BaseAgent(ABC):
    """Agent 抽象基类。

    子类必须实现:
        name        — Agent 标识名
        system_prompt — Agent 的系统提示词
        run(query, context) — 执行 Agent 任务
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Agent 名称（e.g. 'research', 'risk', 'advisor', 'compliance'）。"""
        ...

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """Agent 的系统提示词。"""
        ...

    def _call_llm(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        tools: list[dict] | None = None,
    ) -> dict:
        """调用 DeepSeek LLM。

        Args:
            messages:    消息列表
            temperature: 温度参数
            tools:       可选的工具定义列表

        Returns:
            {"content": str, "tool_calls": list | None, "usage": dict}
        """
        payload = {
            "model": settings.DEEPSEEK_MODEL,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools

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
            choice = data["choices"][0]
            msg = choice.get("message", {})
            return {
                "content": msg.get("content", ""),
                "tool_calls": msg.get("tool_calls"),
                "usage": data.get("usage", {}),
            }
        except Exception as e:
            logger.error("[%s] LLM call failed: %s", self.name, e)
            return {"content": f"[{self.name} 执行失败: {e}]", "tool_calls": None, "usage": {}}

    def _execute_tool(self, name: str, arguments: dict) -> dict:
        """执行单个工具。"""
        from app.services.tools import tool_manager
        return tool_manager.execute(name, **arguments)

    @abstractmethod
    def run(self, query: str, context: dict | None = None) -> dict:
        """执行 Agent 任务。

        Args:
            query:   用户原始问题
            context: 上游 Agent 的产出数据，格式:
                     {"research": {...}, "risk": {...}, "advisor": {...}}

        Returns:
            {"agent": self.name, "output": str, "data": dict, "usage": dict}
        """
        ...
