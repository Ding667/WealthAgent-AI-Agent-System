"""管理后台 API：Dashboard 聚合、Traces/Eval 管理端查询。

Phase 10-25:
    GET /api/admin/dashboard    — 聚合统计数据
    GET /api/admin/traces       — 所有 Traces（含筛选/分页）
    GET /api/admin/evaluations  — 所有评测记录（含趋势）

Phase 10-28: 增加 RBAC 权限保护 (require_permission("admin.access"))
"""
from fastapi import APIRouter, Depends, Query

from app.services.admin_service import (
    get_dashboard_stats,
    get_all_traces,
    get_all_evaluations,
)
from app.schemas.response import ApiResponse
from app.security.rbac import require_permission
from app.core.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.get("/admin/dashboard", response_model=ApiResponse)
def api_dashboard(
    _perm: None = Depends(require_permission("admin.access")),
):
    """Dashboard 聚合统计。

    返回:
        user_count, total_requests, total_tokens, avg_response_ms, daily_stats
    """
    data = get_dashboard_stats()
    return ApiResponse(code=200, message="ok", data=data)


@router.get("/admin/traces", response_model=ApiResponse)
def api_all_traces(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status: str = Query("", max_length=20),
    mode: str = Query("", max_length=20),
    _perm: None = Depends(require_permission("admin.access")),
):
    """管理端查询所有 Agent Trace（跨用户）。

    Query:
        limit:  返回数量 (1-100)
        offset: 偏移量
        status: 状态筛选 (success/failed/running)
        mode:   模式筛选 (direct/planning/reflection)
    """
    data = get_all_traces(limit=limit, offset=offset, status=status, mode=mode)
    return ApiResponse(code=200, message="ok", data=data)


@router.get("/admin/evaluations", response_model=ApiResponse)
def api_all_evaluations(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    days: int = Query(30, ge=1, le=365),
    _perm: None = Depends(require_permission("admin.access")),
):
    """管理端查询所有评测记录（跨用户），含评分趋势数据。

    Query:
        limit:  返回数量 (1-100)
        offset: 偏移量
        days:   统计天数范围
    """
    data = get_all_evaluations(limit=limit, offset=offset, days=days)
    return ApiResponse(code=200, message="ok", data=data)
