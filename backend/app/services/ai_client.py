"""DeepSeek AI 客户端（预留接口，第一阶段不实现）。

后续阶段将在这里封装：
- chat(messages)         普通对话
- chat_stream(messages)  流式对话（SSE）
- 基金分析相关的 Agent 工具调用
"""
from app.core.config import settings


class DeepSeekClient:
    def __init__(self) -> None:
        self.api_key = settings.DEEPSEEK_API_KEY
        self.base_url = settings.DEEPSEEK_BASE_URL

    @property
    def is_configured(self) -> bool:
        """是否已配置 API Key（前端可据此提示用户）。"""
        return bool(self.api_key)

    def chat(self, messages: list[dict]) -> str:
        raise NotImplementedError("第二阶段实现 DeepSeek 对话能力")


deepseek_client = DeepSeekClient()
