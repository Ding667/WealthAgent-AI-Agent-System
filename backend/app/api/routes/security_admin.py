"""安全管理 API：安全日志查询、统计、限流状态。

Phase 10-28:
    GET  /api/admin/security/logs       — 安全日志（分页）
    GET  /api/admin/security/stats      — 安全统计
    GET  /api/admin/security/rate-limit — 当前限流状态

权限: 需要 admin.access 权限
"""

from fastapi import APIRouter, Depends, Query, HTTPException

from app.core.security import get_current_admin_user
from app.db.models import User
from app.security.prompt_guard import PromptGuard
from app.security.rate_limiter import rate_limiter
from app.core.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()


# ============================================================
# GET /api/admin/security/logs
# ============================================================

@router.get("/admin/security/logs")
def security_logs(
    admin: User = Depends(get_current_admin_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    risk_type: str = Query("", max_length=30),
    risk_level: str = Query("", max_length=10),
    user_id: int = Query(0, ge=0),
):
    """查询安全审计日志（分页）。

    Query:
        page:       页码 (≥1)
        page_size:  每页数量 (1-100)
        risk_type:  风险类型筛选: injection/jailbreak/privilege/violation/false_return/leak/redact
        risk_level: 风险等级筛选: low/medium/high/critical
        user_id:    用户 ID 筛选 (0=全部)

    Returns:
        {total, page, page_size, logs: [{id, user_id, risk_type, risk_level, content, action, created_at}]}
    """
    uid = user_id if user_id > 0 else None
    result = PromptGuard.get_logs(user_id=uid, risk_type=risk_type or None,
                                  page=page, page_size=page_size)

    # 按风险等级筛选
    if risk_level and result.get("logs"):
        result["logs"] = [r for r in result["logs"] if r.get("risk_level") == risk_level]
        result["total"] = len(result["logs"])

    logger.info("[security-api] logs query: page=%d type=%s level=%s uid=%s total=%d",
                page, risk_type or "all", risk_level or "all", uid or "all",
                result.get("total", 0))

    return {
        "code": 200,
        "message": "ok",
        "data": result,
    }


# ============================================================
# GET /api/admin/security/stats
# ============================================================

@router.get("/admin/security/stats")
def security_stats(
    admin: User = Depends(get_current_admin_user),
    user_id: int = Query(0, ge=0),
):
    """获取安全统计数据。

    Query:
        user_id: 用户 ID (0=全部)

    Returns:
        {total, blocked, monitored, redacted, by_type: {injection: N, jailbreak: N, ...}}
    """
    uid = user_id if user_id > 0 else None
    stats = PromptGuard.get_log_stats(user_id=uid)

    logger.info("[security-api] stats: total=%d blocked=%d monitored=%d",
                stats.get("total", 0), stats.get("blocked", 0), stats.get("monitored", 0))

    return {
        "code": 200,
        "message": "ok",
        "data": stats,
    }


# ============================================================
# GET /api/admin/security/rate-limit
# ============================================================

@router.get("/admin/security/rate-limit")
def rate_limit_status(
    admin: User = Depends(get_current_admin_user),
    user_id: int = Query(0, ge=0, description="查询指定用户的限流状态"),
):
    """查询当前限流状态。

    Query:
        user_id: 用户 ID (0=查询全局限流)

    Returns:
        {enabled, backend, limits: [{name, key, current, limit, remaining, window_seconds}]}
    """
    from app.core.config import settings

    limits = []

    # 查询各项限流策略的状态
    if user_id > 0:
        key = f"user:{user_id}"
        for name, per_min, window in [
            ("chat", settings.RATE_LIMIT_CHAT_PER_MINUTE, 60),
            ("upload", settings.RATE_LIMIT_UPLOAD_PER_MINUTE, 60),
            ("auth", settings.RATE_LIMIT_AUTH_PER_MINUTE, 60),
        ]:
            status = rate_limiter.get_status(name, per_min, window, key)
            limits.append(status)

        # 小时级
        hourly = rate_limiter.get_status(
            "chat_hourly", settings.RATE_LIMIT_CHAT_PER_HOUR, 3600, key,
        )
        limits.append(hourly)
    else:
        # 全局
        global_status = rate_limiter.get_status(
            "global", settings.RATE_LIMIT_GLOBAL_PER_MINUTE, 60, "global",
        )
        limits.append(global_status)

    return {
        "code": 200,
        "message": "ok",
        "data": {
            "enabled": settings.RATE_LIMIT_ENABLED,
            "backend": settings.RATE_LIMIT_BACKEND,
            "limits": limits,
        },
    }


# ============================================================
# POST /api/admin/security/rate-limit/reset
# ============================================================

@router.post("/admin/security/rate-limit/reset")
def reset_rate_limit(
    admin: User = Depends(get_current_admin_user),
    user_id: int = Query(0, ge=0),
    policy: str = Query("", max_length=30),
):
    """重置限流窗口（管理员操作）。

    Query:
        user_id: 用户 ID (0=重置全局)
        policy:  策略名称 (空=所有)

    Returns:
        {reset: true}
    """
    from app.core.config import settings

    if user_id > 0:
        key = f"user:{user_id}"
    else:
        key = "global"

    # 重置各项策略
    policies = [
        ("chat", settings.RATE_LIMIT_CHAT_PER_MINUTE, 60),
        ("chat_hourly", settings.RATE_LIMIT_CHAT_PER_HOUR, 3600),
        ("upload", settings.RATE_LIMIT_UPLOAD_PER_MINUTE, 60),
        ("auth", settings.RATE_LIMIT_AUTH_PER_MINUTE, 60),
        ("global", settings.RATE_LIMIT_GLOBAL_PER_MINUTE, 60),
    ]

    for name, max_req, window in policies:
        if not policy or name == policy:
            rate_limiter.reset(name, max_req, window, key)

    logger.info("[security-api] rate limit reset: user_id=%d policy=%s", user_id, policy or "all")

    return {
        "code": 200,
        "message": "ok",
        "data": {"reset": True},
    }
