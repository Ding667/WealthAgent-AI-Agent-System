"""请求日志中间件：记录每个 HTTP 请求的方法、路径、耗时、状态码。"""
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.logger import get_logger
from app.services.system_log_service import record_system_log

logger = get_logger("request")


class RequestLogMiddleware(BaseHTTPMiddleware):
    """记录每个 HTTP 请求的关键信息，注入 X-Request-ID。"""

    async def dispatch(self, request: Request, call_next):
        incoming_request_id = request.headers.get("x-request-id")
        request_id = incoming_request_id.strip()[:64] if incoming_request_id else str(uuid.uuid4())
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

        # 仅持久化管理接口的拒绝和服务端错误；普通请求、健康检查和静态资源
        # 继续走应用日志，避免系统日志表被高频无关请求填满。
        if response.status_code >= 500 or (
            response.status_code in (401, 403) and request.url.path.startswith("/api/admin")
        ):
            status = "failed" if response.status_code >= 500 else "rejected"
            severity = "error" if response.status_code >= 500 else "warning"
            event_code = "http.request.failed" if response.status_code >= 500 else "http.request.denied"
            current_user = getattr(request.state, "current_user", None)
            record_system_log(
                category="access", event_code=event_code,
                message="HTTP 请求失败" if response.status_code >= 500 else "HTTP 请求被拒绝",
                status=status, severity=severity,
                detail={"status_code": response.status_code},
                actor_user_id=getattr(current_user, "id", None),
                actor_username_snapshot=getattr(current_user, "username", None),
                request_id=request_id, http_method=request.method,
                http_path=request.url.path,
                user_agent=request.headers.get("user-agent"),
                duration_ms=int(duration_ms), error_code=f"HTTP_{response.status_code}",
            )

        response.headers["X-Request-ID"] = request_id
        return response
