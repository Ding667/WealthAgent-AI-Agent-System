"""健康检查路由：验证服务、数据库、Redis 是否正常。

K8s 探针:
    liveness:  GET /api/health          → 进程存活
    readiness: GET /api/health/ready     → DB + Redis 就绪
    startup:   GET /api/health           → 服务启动完成
"""
import os
import time

import redis
from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import settings
from app.db.database import engine

router = APIRouter(tags=["health"])

_START_TIME = time.time()


@router.get("/health")
def health():
    """Liveness probe: 进程存活检查（K8s 重启用）。"""
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "uptime_seconds": round(time.time() - _START_TIME, 1),
    }


@router.get("/health/db")
def health_db():
    """数据库连通性检查。"""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        return {"status": "error", "database": "unreachable", "detail": str(exc)}


@router.get("/health/redis")
def health_redis():
    """Redis 连通性检查。"""
    try:
        r = redis.from_url(settings.REDIS_URL)
        r.ping()
        r.close()
        return {"status": "ok", "redis": "connected"}
    except Exception as exc:
        return {"status": "error", "redis": "unreachable", "detail": str(exc)}


@router.get("/health/ready")
def health_ready():
    """Readiness probe: 服务是否准备好接收流量（DB + Redis 都正常）。"""
    checks = {
        "database": "unknown",
        "redis": "unknown",
    }
    healthy = True

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = "connected"
    except Exception as exc:
        checks["database"] = f"error: {exc}"
        healthy = False

    try:
        r = redis.from_url(settings.REDIS_URL)
        r.ping()
        r.close()
        checks["redis"] = "connected"
    except Exception as exc:
        checks["redis"] = f"error: {exc}"
        healthy = False

    status_code = 200 if healthy else 503
    return {
        "status": "ok" if healthy else "degraded",
        "checks": checks,
        "uptime_seconds": round(time.time() - _START_TIME, 1),
    }, status_code  # type: ignore[return-value]


@router.get("/health/metrics")
def health_metrics():
    """轻量运行时指标。"""
    import psutil
    proc = psutil.Process()
    mem = proc.memory_info()
    return {
        "pid": os.getpid(),
        "memory_rss_mb": round(mem.rss / 1024 / 1024, 2),
        "memory_vms_mb": round(mem.vms / 1024 / 1024, 2),
        "cpu_percent": proc.cpu_percent(interval=0.1),
        "uptime_seconds": round(time.time() - _START_TIME, 1),
        "open_files": len(proc.open_files()),
    }
