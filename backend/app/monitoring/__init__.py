"""监控模块：Prometheus 指标 + 异常告警 + 请求中间件。

模块：
    metrics.py      — 所有 Prometheus 指标定义与便捷追踪函数
    alerts.py       — Agent 异常告警检测（LLM/Tool/RAG/Reflection）
    middleware.py   — HTTP 请求指标中间件

使用方式：
    from app.monitoring.metrics import track_request, track_token, track_agent, track_tool, track_rag, track_llm, track_reflection
    from app.monitoring.alerts import AlertManager

兼容已有 AgentTrace / Evaluation 系统，所有操作失败时静默降级。
"""

from app.monitoring.metrics import (
    track_request,
    track_token,
    track_agent,
    track_tool,
    track_rag,
    track_llm,
    track_reflection,
    generate_metrics,
)
from app.monitoring.alerts import AlertManager
from app.monitoring.middleware import PrometheusMiddleware

__all__ = [
    "track_request",
    "track_token",
    "track_agent",
    "track_tool",
    "track_rag",
    "track_llm",
    "track_reflection",
    "generate_metrics",
    "AlertManager",
    "PrometheusMiddleware",
]
