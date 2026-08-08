"""请求日志中间件：记录每个 HTTP 请求的方法、路径、耗时、状态码。"""
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.logger import get_logger

logger = get_logger("request")


class RequestLogMiddleware(BaseHTTPMiddleware):
    """记录每个 HTTP 请求的关键信息，注入 X-Request-ID。"""

    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())[:8]
        request.state.request_id = request_id

        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000

        logger.info(
            "[%s] %s %s → %d  (%.2fms)",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )

        response.headers["X-Request-ID"] = request_id
        return response
