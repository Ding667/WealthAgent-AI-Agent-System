"""Tool 执行上下文。"""
from dataclasses import dataclass


@dataclass(frozen=True)
class ExecutionContext:
    """在不同 Agent/协议之间传递的统一执行元数据。"""

    user_id: int | None = None
    user_level: str | None = None
    tenant_id: int | None = None
    trace_id: int | None = None
    request_id: str | None = None
    session_id: int | None = None
    mode: str | None = None
