"""Chat 相关 Pydantic schema。"""
from datetime import datetime

from pydantic import BaseModel


class ChatOut(BaseModel):
    """聊天响应。"""
    question: str
    answer: str
    trace_id: int | None = None
    rag_sources: list[dict] = []
    memory_saved: bool
    memory_status: str
    financial_capture: dict | None = None


class HistoryOut(BaseModel):
    """聊天历史记录。"""
    id: int
    user_id_fk: int
    message: str
    answer: str
    created_at: datetime

    model_config = {"from_attributes": True}
