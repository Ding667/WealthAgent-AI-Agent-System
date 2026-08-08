"""全局异常处理器 —— 将所有异常统一转换为 {code, message, trace_id, data} 格式。"""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import BusinessException
from app.core.logger import get_logger

logger = get_logger("exception_handler")


def _get_trace_id(request: Request) -> str:
    """从请求上下文中提取 trace_id（由 RequestLogMiddleware 注入）。"""
    return getattr(request.state, "request_id", None) or "unknown"


async def business_exception_handler(request: Request, exc: BusinessException) -> JSONResponse:
    """BusinessException → {code, message, trace_id, data: null}。"""
    trace_id = _get_trace_id(request)
    logger.warning("[%s] BusinessException code=%d: %s", trace_id, exc.code, exc.message)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,
            "message": exc.message,
            "trace_id": trace_id,
            "data": None,
        },
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """标准 HTTPException（包括 FastAPI 的认证/授权异常）→ 统一格式。"""
    trace_id = _get_trace_id(request)
    logger.warning("[%s] HTTPException status=%d: %s", trace_id, exc.status_code, exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.status_code,
            "message": exc.detail,
            "trace_id": trace_id,
            "data": None,
        },
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """请求参数校验失败 → 422。"""
    trace_id = _get_trace_id(request)
    errors = exc.errors()
    detail = "; ".join(
        f"{e['loc'][-1] if e['loc'] else '?'}: {e['msg']}"
        for e in errors
    )
    logger.warning("[%s] ValidationError: %s", trace_id, detail)
    return JSONResponse(
        status_code=422,
        content={
            "code": 422,
            "message": detail,
            "trace_id": trace_id,
            "data": None,
        },
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """兜底：未预期的内部错误 → 500，包含 trace_id 便于定位。"""
    import traceback

    trace_id = _get_trace_id(request)
    logger.error(
        "[%s] %s %s → %s: %s\n%s",
        trace_id,
        request.method, request.url.path,
        type(exc).__name__, exc,
        traceback.format_exc(),
    )
    return JSONResponse(
        status_code=500,
        content={
            "code": 500,
            "message": "internal server error",
            "trace_id": trace_id,
            "data": None,
        },
    )