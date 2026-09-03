"""FastAPI 应用入口。

启动方式（backend 目录下）：
    uvicorn app.main:app --reload
"""
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.routes.health import router as health_router
from app.api.routes.chat import router as chat_router
from app.api.routes.chat_stream import router as chat_stream_router
from app.api.routes.memory import router as memory_router
from app.api.routes.history import router as history_router
from app.api.routes.user import router as user_router
from app.api.routes.auth import router as auth_router
from app.api.routes.usage import router as usage_router
from app.api.routes.document import router as document_router
from app.api.routes.conversation import router as conversation_router
from app.api.routes.trace import router as trace_router
from app.api.routes.prompt import router as prompt_router
from app.api.routes.benchmark import router as benchmark_router
from app.api.routes.workflow import router as workflow_router
from app.api.routes.task import router as task_router
from app.api.routes.feedback import router as feedback_router
from app.api.routes.knowledge import router as knowledge_router
from app.api.routes.admin import router as admin_router
from app.api.routes.admin_v2 import router as admin_v2_router
from app.api.routes.security_admin import router as security_admin_router
from app.api.routes.metrics import router as metrics_router
from app.api.routes.financial_report import router as financial_report_router
from app.api.routes.financial_data import router as financial_data_router
from app.api.routes.user_tools import router as user_tools_router
from app.core.config import settings
from app.core.logger import setup_logging
from app.core.exceptions import BusinessException
from app.core.exception_handlers import (
    business_exception_handler,
    http_exception_handler,
    validation_exception_handler,
    generic_exception_handler,
)
from app.middleware.request_log import RequestLogMiddleware
from app.monitoring.middleware import PrometheusMiddleware
from app.db.database import dispose_db_session


# ---- P0-5: 数据库会话清理中间件 ----
class DBSessionMiddleware(BaseHTTPMiddleware):
    """每个请求结束后释放 scoped_session。

    即使中间件或路由处理器内部调用了 SessionLocal().close()，
    此中间件仍会调用 scoped_session.remove() 确保线程本地清空。
    """

    async def dispatch(self, request, call_next):
        try:
            response = await call_next(request)
            return response
        finally:
            dispose_db_session()


def _validate_security_settings() -> None:
    """P0-3: 启动时强制校验安全关键配置，拒绝使用不安全默认值运行。"""
    import sys

    if not settings.JWT_SECRET_KEY:
        print(
            "\n============================================================\n"
            "  SECURITY ERROR: JWT_SECRET_KEY is not configured!\n"
            "  Set JWT_SECRET_KEY in .env file or environment variable.\n"
            "  Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(32))\"\n"
            "============================================================\n",
            file=sys.stderr,
        )
        sys.exit(1)


def create_app() -> FastAPI:
    """应用工厂：集中完成中间件、路由、异常处理器注册，便于测试时创建独立实例。"""
    # ---- 日志系统最先初始化（使用 settings 配置）----
    level = getattr(logging, getattr(settings, "LOG_LEVEL", "INFO").upper(), logging.INFO)
    setup_logging(
        log_dir=getattr(settings, "LOG_DIR", "logs"),
        level=level,
        format_type=getattr(settings, "LOG_FORMAT_TYPE", "text"),
        backup_count=getattr(settings, "LOG_BACKUP_COUNT", 5),
    )

    # ---- P0-3 修复：启动时强制校验 JWT 密钥 ----
    _validate_security_settings()

    app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION)

    # ---- P0-5: 数据库会话中间件（最外层，确保请求结束必定释放 session）----
    app.add_middleware(DBSessionMiddleware)

    # ---- 请求日志中间件（CORS 之前，确保所有请求都被记录）----
    app.add_middleware(RequestLogMiddleware)

    # Prometheus 指标中间件（请求计数 + 延迟直方图）
    if getattr(settings, "MONITORING_ENABLED", True):
        app.add_middleware(PrometheusMiddleware)

    # CORS：开发阶段允许前端 dev server 跨域调用
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 全局异常处理器 —— 优先级：BusinessException > HTTPException > ValidationError > 兜底
    app.add_exception_handler(BusinessException, business_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # 所有业务路由统一挂在 /api 前缀下，与前端代理约定一致
    app.include_router(health_router, prefix="/api")
    app.include_router(chat_router, prefix="/api")
    app.include_router(chat_stream_router, prefix="/api")
    app.include_router(history_router, prefix="/api")
    app.include_router(memory_router, prefix="/api")
    app.include_router(user_router, prefix="/api")
    app.include_router(auth_router, prefix="/api")
    app.include_router(usage_router, prefix="/api")
    app.include_router(document_router, prefix="/api")
    app.include_router(conversation_router, prefix="/api")
    app.include_router(trace_router, prefix="/api")
    app.include_router(prompt_router, prefix="/api")
    app.include_router(benchmark_router, prefix="/api")
    app.include_router(workflow_router, prefix="/api")
    app.include_router(task_router, prefix="/api")
    app.include_router(feedback_router, prefix="/api")
    app.include_router(knowledge_router, prefix="/api")
    app.include_router(admin_router, prefix="/api")
    app.include_router(admin_v2_router, prefix="/api")
    app.include_router(security_admin_router, prefix="/api")
    app.include_router(metrics_router)  # /metrics 端点（不带 /api 前缀）
    app.include_router(financial_report_router, prefix="/api")
    app.include_router(financial_data_router, prefix="/api")
    app.include_router(user_tools_router, prefix="/api")

    # 启动时初始化种子数据（DB 不可用时优雅降级，不阻断启动）
    _safe_seed("prompt",     "app.services.prompt_service",     "seed_defaults")
    _safe_seed("benchmark",  "app.services.benchmark_service",  "seed_default_cases")
    _safe_seed("workflow",   "app.services.workflow_service",   "seed_default_workflows")
    _safe_seed("permissions","app.services.security_service",   "seed_default_permissions")

    return app


def _safe_seed(name: str, module_path: str, func_name: str) -> None:
    """安全执行种子数据初始化。

    数据库不可用时仅输出 INFO 日志，不抛出异常，确保应用仍可启动。
    """
    import importlib

    logger = logging.getLogger("seed")
    try:
        mod = importlib.import_module(module_path)
        func = getattr(mod, func_name)
        func()
        logger.info("[seed] %s: OK", name)
    except Exception:
        logger.info("[seed] %s: skipped (DB not available yet)", name)


app = create_app()
