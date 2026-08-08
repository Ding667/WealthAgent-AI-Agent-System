"""Prometheus 请求指标中间件：记录 HTTP 请求的 method/path/status/duration。

与 RequestLogMiddleware 互补：后者记录日志，前者收集 Prometheus 指标。
两者共同使用，互不干扰。

注入 request.state.trace_id（如果链路追踪需要）。
"""

import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.logger import get_logger

logger = get_logger(__name__)


class PrometheusMiddleware(BaseHTTPMiddleware):
    """收集每个 HTTP 请求的 Prometheus 指标：count + duration histogram。

    触发顺序（在 main.py 中应位于 CORS / RequestLog 之间）：
        RequestLogMiddleware → PrometheusMiddleware → CORS → 路由

    路径归一化：/api/chat/123 → /api/chat/:id，防止 label 基数爆炸。
    """

    async def dispatch(self, request: Request, call_next):
        # 跳过 metrics 端点自身，避免自引用
        if request.url.path in ("/metrics", "/api/metrics"):
            return await call_next(request)

        # 注入 request_id（如果 RequestLogMiddleware 尚未执行）
        if not hasattr(request.state, "request_id"):
            request.state.request_id = str(uuid.uuid4())[:8]

        start = time.perf_counter()
        status_code = 500  # 默认值

        try:
            response: Response = await call_next(request)
            status_code = response.status_code
            return response
        except Exception:
            status_code = 500
            raise
        finally:
            duration_s = time.perf_counter() - start

            # 异步提交指标（不阻塞响应）
            try:
                from app.monitoring.metrics import track_request
                track_request(
                    method=request.method,
                    path=request.url.path,
                    status_code=status_code,
                    duration_s=duration_s,
                )
            except Exception as e:
                logger.debug("[prometheus_middleware] metric failed: %s", e)
