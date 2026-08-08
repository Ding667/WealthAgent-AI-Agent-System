"""Prometheus 指标定义与便捷追踪函数。

所有指标均为单例，每次 import 后共享同一实例。
操作失败时静默降级，不抛异常、不影响主业务。

指标清单:
    wealth_requests_total{meth od,path,status_code}    — HTTP 请求计数
    wealth_request_duration_seconds{method,path}        — 请求延迟直方图
    wealth_token_usage_total{model,type}                — Token 用量
    wealth_agent_traces_total{mode,status}              — Agent 执行结果
    wealth_tool_calls_total{tool,status}                — 工具调用结果
    wealth_rag_queries_total{has_results}               — RAG 查询统计
    wealth_llm_requests_total{model,status}             — LLM 调用结果
    wealth_reflection_total{approved}                   — Reflection 评估
"""

import os
from functools import lru_cache

from app.core.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# 延迟导入 prometheus_client，避免模块不存在时影响 app 启动
# ---------------------------------------------------------------------------
_HAS_PROMETHEUS = False

try:
    from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest
    _HAS_PROMETHEUS = True
except ImportError:
    logger.warning("[monitoring] prometheus_client not installed, metrics disabled")

    # 提供空实现以保证代码不崩溃
    class _NoopMetric:
        """空指标：所有操作均为空操作。"""
        def labels(self, **kwargs):
            return self
        def inc(self, amount=1):
            pass
        def observe(self, amount):
            pass
        def set(self, amount):
            pass

    Counter = lambda name, doc, labelnames=None: _NoopMetric()  # type: ignore[misc]
    Histogram = lambda name, doc, labelnames=None, buckets=None: _NoopMetric()  # type: ignore[misc]
    Gauge = lambda name, doc, labelnames=None: _NoopMetric()  # type: ignore[misc]
    generate_latest = lambda: b"# prometheus_client not installed\n"


# ---------------------------------------------------------------------------
# 指标定义（只创建一次）
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _init_metrics():
    """初始化所有 Prometheus 指标（单例）。"""
    registry = CollectorRegistry(auto_describe=True)

    request_total = Counter(
        "wealth_requests_total",
        "Total HTTP requests",
        labelnames=["method", "path", "status_code"],
        registry=registry,
    )

    request_duration = Histogram(
        "wealth_request_duration_seconds",
        "HTTP request latency in seconds",
        labelnames=["method", "path"],
        buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0],
        registry=registry,
    )

    token_usage = Counter(
        "wealth_token_usage_total",
        "Total token usage by model and type",
        labelnames=["model", "type"],
        registry=registry,
    )

    agent_traces = Counter(
        "wealth_agent_traces_total",
        "Agent execution traces by mode and status",
        labelnames=["mode", "status"],
        registry=registry,
    )

    tool_calls = Counter(
        "wealth_tool_calls_total",
        "Tool call results by tool name and status",
        labelnames=["tool", "status"],
        registry=registry,
    )

    rag_queries = Counter(
        "wealth_rag_queries_total",
        "RAG query results by whether results found",
        labelnames=["has_results"],
        registry=registry,
    )

    llm_requests = Counter(
        "wealth_llm_requests_total",
        "LLM API call results by model and status",
        labelnames=["model", "status"],
        registry=registry,
    )

    reflection_total = Counter(
        "wealth_reflection_total",
        "Reflection evaluation results by approved status",
        labelnames=["approved"],
        registry=registry,
    )

    active_sessions = Gauge(
        "wealth_active_sessions",
        "Current active session count (estimated)",
        registry=registry,
    )

    return registry, {
        "request_total": request_total,
        "request_duration": request_duration,
        "token_usage": token_usage,
        "agent_traces": agent_traces,
        "tool_calls": tool_calls,
        "rag_queries": rag_queries,
        "llm_requests": llm_requests,
        "reflection_total": reflection_total,
        "active_sessions": active_sessions,
    }


# ---------------------------------------------------------------------------
# 便捷追踪函数（安全包裹，失败时静默降级）
# ---------------------------------------------------------------------------
def _safe_metric(func):
    """装饰器：指标操作失败时仅记录警告，不抛异常、不影响主业务。"""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            logger.debug("[monitoring] metric operation failed (degraded): %s", e)
            return None
    return wrapper


@_safe_metric
def track_request(method: str, path: str, status_code: int, duration_s: float) -> None:
    """记录一个 HTTP 请求。

    Args:
        method:      HTTP 方法（GET/POST...）
        path:        路由路径（去掉 query string）
        status_code: 响应状态码
        duration_s:  请求耗时（秒）
    """
    if not _HAS_PROMETHEUS:
        return
    metrics = _init_metrics()[1]
    # 将 path 参数化，避免高基数（如 /chat/123 → /chat/:id）
    normalized_path = _normalize_path(path)
    metrics["request_total"].labels(method=method, path=normalized_path,
                                     status_code=str(status_code)).inc()
    metrics["request_duration"].labels(method=method, path=normalized_path).observe(duration_s)


@_safe_metric
def track_token(model: str, usage: dict) -> None:
    """记录一次 LLM 调用的 token 用量。

    Args:
        model: 模型名称（如 deepseek-chat）
        usage: {"prompt_tokens": N, "completion_tokens": N, "total_tokens": N}
    """
    if not _HAS_PROMETHEUS:
        return
    metrics = _init_metrics()[1]
    m = metrics["token_usage"]
    for key, label in [("prompt_tokens", "prompt"), ("completion_tokens", "completion"),
                        ("total_tokens", "total")]:
        count = usage.get(key, 0)
        if count:
            m.labels(model=model, type=label).inc(count)


@_safe_metric
def track_agent(mode: str, status: str) -> None:
    """记录一次 Agent 执行。

    Args:
        mode:   执行模式（direct / planning / reflection）
        status: 执行结果（success / failed）
    """
    if not _HAS_PROMETHEUS:
        return
    _init_metrics()[1]["agent_traces"].labels(mode=mode, status=status).inc()


@_safe_metric
def track_tool(tool_name: str, status: str) -> None:
    """记录一次工具调用。

    Args:
        tool_name: 工具名称
        status:    调用结果（success / error）
    """
    if not _HAS_PROMETHEUS:
        return
    _init_metrics()[1]["tool_calls"].labels(tool=tool_name, status=status).inc()


@_safe_metric
def track_rag(has_results: bool) -> None:
    """记录一次 RAG 查询。

    Args:
        has_results: 是否检索到知识片段（score > 0.5）
    """
    if not _HAS_PROMETHEUS:
        return
    _init_metrics()[1]["rag_queries"].labels(
        has_results="true" if has_results else "false"
    ).inc()


@_safe_metric
def track_llm(model: str, status: str) -> None:
    """记录一次 LLM API 调用。

    Args:
        model:  模型名称
        status: 调用结果（success / error）
    """
    if not _HAS_PROMETHEUS:
        return
    _init_metrics()[1]["llm_requests"].labels(model=model, status=status).inc()


@_safe_metric
def track_reflection(approved: bool) -> None:
    """记录一次 Reflection 评估结果。

    Args:
        approved: 是否通过自评
    """
    if not _HAS_PROMETHEUS:
        return
    _init_metrics()[1]["reflection_total"].labels(
        approved="true" if approved else "false"
    ).inc()


@_safe_metric
def track_active_sessions(count: int) -> None:
    """设置当前活跃会话数（估计值）。

    Args:
        count: 活跃会话数
    """
    if not _HAS_PROMETHEUS:
        return
    _init_metrics()[1]["active_sessions"].set(count)


# ---------------------------------------------------------------------------
# 指标导出
# ---------------------------------------------------------------------------
def generate_metrics() -> bytes:
    """生成 Prometheus text 格式的指标数据。

    Returns:
        Prometheus exposition format 字节串
    """
    if not _HAS_PROMETHEUS:
        return b"# prometheus_client not installed\n"
    registry = _init_metrics()[0]
    return generate_latest(registry)


# ---------------------------------------------------------------------------
# 路径归一化
# ---------------------------------------------------------------------------
def _normalize_path(path: str) -> str:
    """将含数字 ID 的路径归一化，避免 label 基数爆炸。

    例如: /api/chat/123/stream → /api/chat/:id/stream
          /api/knowledge/5/status → /api/knowledge/:id/status
    """
    import re
    # 替换路径中的纯数字段
    normalized = re.sub(r'/\d+(?=/|$)', '/:id', path)
    return normalized
