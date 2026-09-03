"""管理后台 V2 API：运营仪表盘、用户管理、API Key 管理、RAG 全局管理、Tool 管理、系统日志。

所有接口需要 admin 权限。
"""
import json
import os
from datetime import datetime, timedelta, date

from fastapi import APIRouter, Depends, Query, HTTPException, UploadFile, File
from sqlalchemy import func, case, or_

from app.db.database import SessionLocal
from app.db.models import (
    User, KnowledgeDocument, SecurityLog, SystemLog, AgentTrace, AIUsage,
    ConversationSession, ConversationMessage, AgentTraceStep, FinancialDataCapture,
    Memory, Document,
)
from app.core.security import get_current_admin_user, hash_password
from app.core.config import settings
from app.core.logger import get_logger
from app.schemas.response import ApiResponse
from app.services.admin_service import get_dashboard_stats
from app.services.tools.lifecycle import (
    create_custom_tool,
    create_tool_from_markdown,
    delete_tool,
    get_tool_state,
    list_tool_metadata,
    set_tool_status,
    update_custom_tool,
)
from app.services.auth_service import get_user_roles
from app.services.system_log_service import record_system_log
from app.services.security_service import filter_sensitive_info

logger = get_logger(__name__)
router = APIRouter()


def _record_admin_event(*, admin: User, event_code: str, message: str,
                        status: str = "success", severity: str = "info",
                        detail: dict | None = None, subject_user_id: int | None = None,
                        resource_type: str | None = None, resource_id: str | int | None = None,
                        db=None, error_code: str | None = None) -> None:
    """记录后台操作摘要；可与管理员业务事务共用会话。"""
    record_system_log(
        category="admin", event_code=event_code, message=message,
        status=status, severity=severity, detail=detail,
        actor_user_id=admin.id, actor_username_snapshot=admin.username,
        subject_user_id=subject_user_id, tenant_id=getattr(admin, "tenant_id", None),
        resource_type=resource_type, resource_id=resource_id,
        error_code=error_code, db=db, commit=db is None,
    )


# ============================================================
# 1. 运营仪表盘
# ============================================================

@router.get("/admin/v2/dashboard")
def v2_dashboard(admin: User = Depends(get_current_admin_user)):
    """运营仪表盘聚合数据。"""
    data = get_dashboard_stats()
    return ApiResponse(code=200, message="ok", data=data)


@router.get("/admin/v2/agent-performance")
def v2_agent_performance(admin: User = Depends(get_current_admin_user)):
    """Agent 性能面板：响应时间趋势、Token消耗趋势、错误率统计。"""
    db = SessionLocal()
    try:
        now = datetime.now()
        thirty_days_ago = now - timedelta(days=30)

        # ---- 每日平均响应时间 ----
        resp_rows = (
            db.query(
                func.date(AgentTrace.created_at).label("date"),
                func.avg(AgentTraceStep.duration_ms).label("avg_ms"),
            )
            .join(AgentTraceStep, AgentTraceStep.trace_id_fk == AgentTrace.id)
            .filter(AgentTraceStep.step_type == "generation")
            .filter(AgentTrace.created_at >= thirty_days_ago)
            .group_by(func.date(AgentTrace.created_at))
            .order_by("date")
            .all()
        )
        resp_map = {str(row.date): round(float(row.avg_ms or 0), 0) for row in resp_rows}
        daily_response_time = []
        for i in range(29, -1, -1):
            d = (now - timedelta(days=i)).date()
            daily_response_time.append({
                "date": str(d),
                "avg_response_ms": resp_map.get(str(d), 0),
            })

        # ---- 每日 Token 消耗 ----
        token_rows = (
            db.query(
                func.date(AgentTrace.created_at).label("date"),
                func.coalesce(func.sum(AgentTrace.total_tokens), 0).label("tokens"),
            )
            .filter(AgentTrace.created_at >= thirty_days_ago)
            .group_by(func.date(AgentTrace.created_at))
            .order_by("date")
            .all()
        )
        token_map = {str(row.date): int(row.tokens) for row in token_rows}
        daily_token_consumption = []
        for i in range(29, -1, -1):
            d = (now - timedelta(days=i)).date()
            daily_token_consumption.append({
                "date": str(d),
                "tokens": token_map.get(str(d), 0),
            })

        # ---- 错误率统计 ----
        success_count = (
            db.query(func.count(AgentTrace.id))
            .filter(AgentTrace.status == "success")
            .scalar()
        ) or 0
        failed_count = (
            db.query(func.count(AgentTrace.id))
            .filter(AgentTrace.status == "failed")
            .scalar()
        ) or 0
        total_count = success_count + failed_count
        success_rate = round(success_count / total_count * 100, 1) if total_count > 0 else 0

        # ---- 今日错误数 ----
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_failed = (
            db.query(func.count(AgentTrace.id))
            .filter(AgentTrace.status == "failed", AgentTrace.created_at >= today_start)
            .scalar()
        ) or 0

        return ApiResponse(code=200, message="ok", data={
            "daily_response_time": daily_response_time,
            "daily_token_consumption": daily_token_consumption,
            "error_rate": {
                "success_count": success_count,
                "failed_count": failed_count,
                "total_count": total_count,
                "success_rate": success_rate,
                "today_failed": today_failed,
            },
        })
    finally:
        db.close()


@router.get("/admin/v2/conversation-insights")
def v2_conversation_insights(admin: User = Depends(get_current_admin_user)):
    """对话质量分析 + 工具调用分析 + 知识库统计 + 财务数据概览。"""
    db = SessionLocal()
    try:
        now = datetime.now()
        thirty_days_ago = now - timedelta(days=30)

        # ========================================
        # 功能3：对话质量分析 - 每日平均对话轮次
        # ========================================
        daily_turns = []
        for i in range(29, -1, -1):
            day = (now - timedelta(days=i)).date()
            day_start = datetime.combine(day, datetime.min.time())
            day_end = datetime.combine(day, datetime.max.time())

            # 当天创建的会话数
            session_count = (
                db.query(func.count(ConversationSession.id))
                .filter(ConversationSession.created_at >= day_start,
                        ConversationSession.created_at <= day_end)
                .scalar()
            ) or 0

            # 当天创建的所有会话的消息总数
            msg_count = (
                db.query(func.count(ConversationMessage.id))
                .join(ConversationSession, ConversationMessage.session_id_fk == ConversationSession.id)
                .filter(ConversationSession.created_at >= day_start,
                        ConversationSession.created_at <= day_end)
                .scalar()
            ) or 0

            avg_turns = round(msg_count / session_count, 1) if session_count > 0 else 0
            daily_turns.append({
                "date": str(day),
                "sessions": session_count,
                "messages": msg_count,
                "avg_turns": avg_turns,
            })

        # 整体平均轮次
        total_sessions = db.query(func.count(ConversationSession.id)).scalar() or 0
        total_messages = db.query(func.count(ConversationMessage.id)).scalar() or 0
        overall_avg_turns = round(total_messages / total_sessions, 1) if total_sessions > 0 else 0

        # ========================================
        # 功能4：工具调用分析 - 各工具成功率/平均耗时
        # ========================================
        tool_rows = (
            db.query(
                AgentTraceStep.step_name,
                func.count(AgentTraceStep.id).label("total"),
                func.sum(case((AgentTrace.status == "success", 1), else_=0)).label("success"),
                func.avg(AgentTraceStep.duration_ms).label("avg_duration"),
            )
            .join(AgentTrace, AgentTraceStep.trace_id_fk == AgentTrace.id)
            .filter(AgentTraceStep.step_type == "tool")
            .group_by(AgentTraceStep.step_name)
            .order_by(func.count(AgentTraceStep.id).desc())
            .all()
        )
        tool_analysis = [
            {
                "name": row.step_name,
                "total_calls": row.total,
                "success_count": int(row.success or 0),
                "success_rate": round(int(row.success or 0) / row.total * 100, 1) if row.total > 0 else 0,
                "avg_duration_ms": round(float(row.avg_duration or 0), 0),
            }
            for row in tool_rows
        ]

        # ========================================
        # 功能5：知识库使用统计
        # ========================================
        knowledge_tools = ("knowledge_search", "query_knowledge")
        total_knowledge_queries = (
            db.query(func.count(AgentTraceStep.id))
            .filter(AgentTraceStep.step_type == "tool",
                    AgentTraceStep.step_name.in_(knowledge_tools))
            .scalar()
        ) or 0
        knowledge_success = (
            db.query(func.count(AgentTraceStep.id))
            .join(AgentTrace, AgentTraceStep.trace_id_fk == AgentTrace.id)
            .filter(AgentTraceStep.step_type == "tool",
                    AgentTraceStep.step_name.in_(knowledge_tools),
                    AgentTrace.status == "success")
            .scalar()
        ) or 0
        knowledge_hit_rate = round(knowledge_success / total_knowledge_queries * 100, 1) if total_knowledge_queries > 0 else 0

        # 近期知识库查询量趋势
        daily_knowledge = []
        for i in range(29, -1, -1):
            day = (now - timedelta(days=i)).date()
            day_start = datetime.combine(day, datetime.min.time())
            day_end = datetime.combine(day, datetime.max.time())
            cnt = (
                db.query(func.count(AgentTraceStep.id))
                .filter(AgentTraceStep.step_type == "tool",
                        AgentTraceStep.step_name.in_(knowledge_tools),
                        AgentTraceStep.created_at >= day_start,
                        AgentTraceStep.created_at <= day_end)
                .scalar()
            ) or 0
            daily_knowledge.append({"date": str(day), "queries": cnt})

        # ========================================
        # 功能6：财务数据概览
        # ========================================
        financial_captures = (
            db.query(FinancialDataCapture)
            .order_by(FinancialDataCapture.updated_at.desc())
            .limit(5)
            .all()
        )
        latest_update = financial_captures[0].updated_at.isoformat() if financial_captures else None
        pending_count = (
            db.query(func.count(FinancialDataCapture.id))
            .filter(FinancialDataCapture.status == "pending")
            .scalar()
        ) or 0
        total_captures = db.query(func.count(FinancialDataCapture.id)).scalar() or 0

        return ApiResponse(code=200, message="ok", data={
            "conversation_quality": {
                "daily_turns": daily_turns,
                "overall_avg_turns": overall_avg_turns,
                "total_sessions": total_sessions,
                "total_messages": total_messages,
            },
            "tool_analysis": tool_analysis,
            "knowledge_stats": {
                "total_queries": total_knowledge_queries,
                "success_count": knowledge_success,
                "hit_rate": knowledge_hit_rate,
                "daily_queries": daily_knowledge,
            },
            "financial_overview": {
                "total_captures": total_captures,
                "pending_count": pending_count,
                "latest_update": latest_update,
            },
        })
    finally:
        db.close()


@router.get("/admin/v2/user-activity")
def v2_user_activity(admin: User = Depends(get_current_admin_user)):
    """用户活跃度统计：DAU（近30天）+ WAU（近12周）+ 总活跃用户数。"""
    db = SessionLocal()
    try:
        now = datetime.now()

        # ---- DAU: 近30天每日活跃用户数 ----
        dau_rows = (
            db.query(
                func.date(AgentTrace.created_at).label("date"),
                func.count(func.distinct(AgentTrace.user_id_fk)).label("count"),
            )
            .filter(AgentTrace.created_at >= now - timedelta(days=30))
            .group_by(func.date(AgentTrace.created_at))
            .order_by("date")
            .all()
        )

        # 补齐没有数据的日期
        dau_map = {str(row.date): row.count for row in dau_rows}
        dau_data = []
        for i in range(29, -1, -1):
            d = (now - timedelta(days=i)).date()
            dau_data.append({
                "date": str(d),
                "count": dau_map.get(str(d), 0),
            })

        # ---- WAU: 近12周每周活跃用户数 ----
        wau_data = []
        for i in range(11, -1, -1):
            week_start = (now - timedelta(weeks=i + 1)).date()
            week_end = (now - timedelta(weeks=i)).date()
            count = (
                db.query(func.count(func.distinct(AgentTrace.user_id_fk)))
                .filter(
                    func.date(AgentTrace.created_at) >= week_start,
                    func.date(AgentTrace.created_at) < week_end,
                )
                .scalar()
            ) or 0
            wau_data.append({
                "week": f"{week_start.isoformat()}",
                "count": count,
            })

        # ---- 总活跃用户数（有过至少一次对话的用户） ----
        total_active = (
            db.query(func.count(func.distinct(AgentTrace.user_id_fk)))
            .scalar()
        ) or 0

        # ---- 今日活跃用户数 ----
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_active = (
            db.query(func.count(func.distinct(AgentTrace.user_id_fk)))
            .filter(AgentTrace.created_at >= today_start)
            .scalar()
        ) or 0

        return ApiResponse(code=200, message="ok", data={
            "dau": dau_data,
            "wau": wau_data,
            "total_active_users": total_active,
            "today_active_users": today_active,
        })
    finally:
        db.close()


# ============================================================
# 2. 用户管理
# ============================================================

@router.get("/admin/v2/users")
def v2_list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str = Query("", max_length=50),
    admin: User = Depends(get_current_admin_user),
):
    """用户列表（分页 + 搜索），按 ID 降序，含最后活跃时间。"""
    db = SessionLocal()
    try:
        q = db.query(User)
        if keyword:
            q = q.filter(User.username.ilike(f"%{keyword}%"))

        total = q.count()
        users = q.order_by(User.id.asc()).offset((page - 1) * page_size).limit(page_size).all()

        # 批量查询每个用户的最后活跃时间
        user_ids = [u.id for u in users]
        last_active_map = {}
        if user_ids:
            subq = (
                db.query(
                    AgentTrace.user_id_fk,
                    func.max(AgentTrace.created_at).label("last_active"),
                )
                .filter(AgentTrace.user_id_fk.in_(user_ids))
                .group_by(AgentTrace.user_id_fk)
                .all()
            )
            last_active_map = {row.user_id_fk: row.last_active.isoformat() if row.last_active else None for row in subq}

        return ApiResponse(code=200, message="ok", data={
            "total": total,
            "page": page,
            "page_size": page_size,
            "users": [
                {
                    "id": u.id,
                    "username": u.username,
                    "roles": [r.get("role_name", "") for r in get_user_roles(u.id)],
                    "created_at": u.created_at.isoformat() if u.created_at else None,
                    "last_active_time": last_active_map.get(u.id),
                }
                for u in users
            ],
        })
    finally:
        db.close()


@router.put("/admin/v2/users/{user_id}/roles")
def v2_update_user_roles(
    user_id: int,
    body: dict,
    admin: User = Depends(get_current_admin_user),
):
    """更新用户角色：body = {"role": "admin"} 或 {"role": "user"}。"""
    role_name = body.get("role", "")
    if role_name not in ("admin", "user"):
        raise HTTPException(status_code=400, detail="角色必须是 admin 或 user")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")

        from app.db.models import Role, UserRole

        # 删除旧的 admin 角色（如果有）
        admin_role = db.query(Role).filter(Role.name == "admin").first()
        if admin_role:
            db.query(UserRole).filter(
                UserRole.user_id == user_id,
                UserRole.role_id == admin_role.id,
            ).delete()

        # 如果设置为 admin，添加 admin 角色
        if role_name == "admin":
            if not admin_role:
                raise HTTPException(status_code=400, detail="角色 'admin' 不存在，请先创建")
            existing = db.query(UserRole).filter(
                UserRole.user_id == user_id,
                UserRole.role_id == admin_role.id,
            ).first()
            if not existing:
                db.add(UserRole(user_id=user_id, role_id=admin_role.id))

        _record_admin_event(
            admin=admin, event_code="admin.user.role_changed",
            message="用户角色已变更", detail={"role": role_name},
            subject_user_id=user_id, resource_type="user", resource_id=user_id, db=db,
        )
        db.commit()

        # 失效权限缓存
        from app.security.rbac import invalidate_permission_cache
        invalidate_permission_cache(user_id)

        logger.info("[admin] user %d role updated to %s", user_id, role_name)
        return ApiResponse(code=200, message="ok", data={"user_id": user_id, "role": role_name})
    finally:
        db.close()


@router.delete("/admin/v2/users/{user_id}")
def v2_delete_user(
    user_id: int,
    admin: User = Depends(get_current_admin_user),
):
    """删除用户（不可删除自己）。"""
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="不能删除自己")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")

        # 手动删除关联数据（按外键依赖顺序）
        from app.db.models import (
            UserRole, Memory, ChatHistory, AIUsage, Document,
            ConversationSession, ConversationMessage, AgentTrace, AgentTraceStep,
            FinancialAsset, FinancialHolding, FinancialCashflow, FinancialGoal, FinancialDataCapture,
        )

        # 获取该用户的所有会话 ID（用于删除消息）
        session_ids = [s.id for s in db.query(ConversationSession.id).filter(ConversationSession.user_id_fk == user_id).all()]
        if session_ids:
            db.query(ConversationMessage).filter(ConversationMessage.session_id_fk.in_(session_ids)).delete(synchronize_session=False)
            db.query(ConversationSession).filter(ConversationSession.user_id_fk == user_id).delete(synchronize_session=False)

        # 获取该用户的所有追踪 ID（用于删除步骤）
        trace_ids = [t.id for t in db.query(AgentTrace.id).filter(AgentTrace.user_id_fk == user_id).all()]
        if trace_ids:
            db.query(AgentTraceStep).filter(AgentTraceStep.trace_id_fk.in_(trace_ids)).delete(synchronize_session=False)
            db.query(AgentTrace).filter(AgentTrace.user_id_fk == user_id).delete(synchronize_session=False)

        # 删除其他关联记录
        db.query(UserRole).filter(UserRole.user_id == user_id).delete(synchronize_session=False)
        db.query(Memory).filter(Memory.user_id_fk == user_id).delete(synchronize_session=False)
        db.query(ChatHistory).filter(ChatHistory.user_id_fk == user_id).delete(synchronize_session=False)
        db.query(AIUsage).filter(AIUsage.user_id_fk == user_id).delete(synchronize_session=False)
        db.query(Document).filter(Document.user_id_fk == user_id).delete(synchronize_session=False)
        db.query(FinancialAsset).filter(FinancialAsset.user_id_fk == user_id).delete(synchronize_session=False)
        db.query(FinancialHolding).filter(FinancialHolding.user_id_fk == user_id).delete(synchronize_session=False)
        db.query(FinancialCashflow).filter(FinancialCashflow.user_id_fk == user_id).delete(synchronize_session=False)
        db.query(FinancialGoal).filter(FinancialGoal.user_id_fk == user_id).delete(synchronize_session=False)
        db.query(FinancialDataCapture).filter(FinancialDataCapture.user_id_fk == user_id).delete(synchronize_session=False)

        # 最后删除用户
        db.query(User).filter(User.id == user_id).delete()
        _record_admin_event(
            admin=admin, event_code="admin.user.deleted",
            message="用户已删除", detail={"deleted": True},
            subject_user_id=user_id, resource_type="user", resource_id=user_id, db=db,
        )
        db.commit()

        logger.info("[admin] user %d deleted by admin %d", user_id, admin.id)
        return ApiResponse(code=200, message="ok", data={"deleted_id": user_id})
    finally:
        db.close()


@router.get("/admin/v2/users/{user_id}")
def v2_get_user_detail(
    user_id: int,
    admin: User = Depends(get_current_admin_user),
):
    """用户详情：基本信息 + Token 用量 + 近期聊天记录 + 用户画像。"""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")

        # ---- 基本信息 ----
        roles = [r.get("role_name", "") for r in get_user_roles(user.id)]

        # ---- Token 用量统计 ----
        now = datetime.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        def sum_tokens(since):
            return (
                db.query(func.coalesce(func.sum(AIUsage.total_tokens), 0))
                .filter(AIUsage.user_id_fk == user_id, AIUsage.created_at >= since)
                .scalar()
            ) or 0

        token_usage = {
            "today": sum_tokens(today_start),
            "this_month": sum_tokens(month_start),
            "total": sum_tokens(datetime.min),
        }

        # ---- 总对话数 ----
        total_sessions = (
            db.query(func.count(ConversationSession.id))
            .filter(ConversationSession.user_id_fk == user_id)
            .scalar()
        ) or 0

        # ---- 近期聊天记录 ----
        recent_sessions = (
            db.query(ConversationSession)
            .filter(ConversationSession.user_id_fk == user_id)
            .order_by(ConversationSession.created_at.desc())
            .limit(10)
            .all()
        )
        recent_chats = []
        for s in recent_sessions:
            msgs = (
                db.query(ConversationMessage)
                .filter(ConversationMessage.session_id_fk == s.id)
                .order_by(ConversationMessage.created_at)
                .limit(20)
                .all()
            )
            recent_chats.append({
                "session_id": s.id,
                "title": s.title,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "messages": [
                    {
                        "role": m.role,
                        "content": m.content[:200],
                        "created_at": m.created_at.isoformat() if m.created_at else None,
                    }
                    for m in msgs
                ],
            })

        # ---- 用户画像 ----
        memories_count = (
            db.query(func.count(Memory.id))
            .filter(Memory.user_id_fk == user_id)
            .scalar()
        ) or 0
        documents_count = (
            db.query(func.count(Document.id))
            .filter(Document.user_id_fk == user_id)
            .scalar()
        ) or 0
        traces_count = (
            db.query(func.count(AgentTrace.id))
            .filter(AgentTrace.user_id_fk == user_id)
            .scalar()
        ) or 0
        last_active = (
            db.query(func.max(AgentTrace.created_at))
            .filter(AgentTrace.user_id_fk == user_id)
            .scalar()
        )

        return ApiResponse(code=200, message="ok", data={
            "user": {
                "id": user.id,
                "username": user.username,
                "tenant_id": user.tenant_id,
                "roles": roles,
                "created_at": user.created_at.isoformat() if user.created_at else None,
                "last_active_time": last_active.isoformat() if last_active else None,
            },
            "token_usage": token_usage,
            "total_sessions": total_sessions,
            "recent_chats": recent_chats,
            "profile": {
                "memories_count": memories_count,
                "documents_count": documents_count,
                "traces_count": traces_count,
            },
        })
    finally:
        db.close()


@router.post("/admin/v2/users")
def v2_create_user(
    body: dict,
    admin: User = Depends(get_current_admin_user),
):
    """创建用户。body = {"username": "...", "password": "...", "role": "admin"|"user"}。"""
    username = body.get("username", "").strip()
    password = body.get("password", "").strip()
    role_name = body.get("role", "user")

    if not username or not password:
        raise HTTPException(status_code=400, detail="用户名和密码不能为空")
    if len(username) < 3 or len(password) < 6:
        raise HTTPException(status_code=400, detail="用户名至少3位，密码至少6位")

    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            raise HTTPException(status_code=400, detail="用户名已存在")

        new_user = User(
            username=username,
            password_hash=hash_password(password),
        )
        db.add(new_user)
        db.flush()

        # 分配角色
        if role_name in ("admin",):
            from app.db.models import Role, UserRole
            role = db.query(Role).filter(Role.name == "admin").first()
            if role:
                db.add(UserRole(user_id=new_user.id, role_id=role.id))

        _record_admin_event(
            admin=admin, event_code="admin.user.created",
            message="用户已创建", detail={"fields": ["username", "role"], "role": role_name},
            subject_user_id=new_user.id, resource_type="user", resource_id=new_user.id, db=db,
        )
        db.commit()
        logger.info("[admin] user %d (%s) created by admin %d", new_user.id, username, admin.id)
        return ApiResponse(code=200, message="ok", data={
            "id": new_user.id,
            "username": username,
            "role": role_name,
        })
    finally:
        db.close()


@router.put("/admin/v2/users/{user_id}")
def v2_update_user(
    user_id: int,
    body: dict,
    admin: User = Depends(get_current_admin_user),
):
    """更新用户信息。body = {"username": "...", "password": "..."}（可选字段）。"""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")

        username = body.get("username", "").strip()
        password = body.get("password", "").strip()

        if username:
            if len(username) < 3:
                raise HTTPException(status_code=400, detail="用户名至少3位")
            existing = db.query(User).filter(User.username == username, User.id != user_id).first()
            if existing:
                raise HTTPException(status_code=400, detail="用户名已存在")
            user.username = username

        if password:
            if len(password) < 6:
                raise HTTPException(status_code=400, detail="密码至少6位")
            user.password_hash = hash_password(password)

        changed_fields = []
        if username:
            changed_fields.append("username")
        if password:
            changed_fields.append("password")
        _record_admin_event(
            admin=admin, event_code="admin.user.updated",
            message="用户信息已更新", detail={"fields": changed_fields},
            subject_user_id=user_id, resource_type="user", resource_id=user_id, db=db,
        )
        db.commit()
        logger.info("[admin] user %d info updated by admin %d", user_id, admin.id)
        return ApiResponse(code=200, message="ok", data={
            "id": user.id,
            "username": user.username,
        })
    finally:
        db.close()


# ============================================================
# 3. API Key 管理
# ============================================================

@router.get("/admin/v2/api-keys")
def v2_list_api_keys(admin: User = Depends(get_current_admin_user)):
    """列出所有系统 API Key 配置（隐藏密钥中间部分）。"""
    def mask_key(key: str) -> str:
        if not key or len(key) < 8:
            return key
        return key[:6] + "****" + key[-4:]

    return ApiResponse(code=200, message="ok", data={
        "keys": [
            {
                "name": "DeepSeek API Key",
                "key": mask_key(settings.DEEPSEEK_API_KEY),
                "raw_key": settings.DEEPSEEK_API_KEY,
                "base_url": settings.DEEPSEEK_BASE_URL,
                "model": settings.DEEPSEEK_MODEL,
                "source": "env_file",
            },
        ],
        "env_file": os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env")),
    })


@router.put("/admin/v2/api-keys")
def v2_update_api_key(
    body: dict,
    admin: User = Depends(get_current_admin_user),
):
    """更新 API Key。body = {"key": "sk-xxx", "base_url": "...", "model": "..."}。"""
    env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))

    # 读取当前 .env 内容
    env_lines = []
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as f:
            env_lines = f.readlines()

    # 更新指定字段
    updates = {
        "DEEPSEEK_API_KEY": body.get("key", ""),
        "DEEPSEEK_BASE_URL": body.get("base_url", settings.DEEPSEEK_BASE_URL),
        "DEEPSEEK_MODEL": body.get("model", settings.DEEPSEEK_MODEL),
    }

    updated_keys = set()
    new_lines = []
    for line in env_lines:
        stripped = line.strip()
        if stripped and "=" in stripped and not stripped.startswith("#"):
            key = stripped.split("=", 1)[0].strip()
            if key in updates and updates[key]:
                new_lines.append(f"{key}={updates[key]}\n")
                updated_keys.add(key)
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)

    # 添加尚未存在的 key
    for key, val in updates.items():
        if key not in updated_keys and val:
            new_lines.append(f"{key}={val}\n")

    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)

    # 更新运行时环境变量
    for key, val in updates.items():
        if val:
            os.environ[key] = val

    logger.info("[admin] API keys updated by admin %d: %s", admin.id, list(updates.keys()))
    _record_admin_event(
        admin=admin, event_code="admin.api_key.updated",
        message="API Key 配置已更新", detail={"fields": sorted(updates.keys())},
        resource_type="api_key", resource_id="environment",
    )
    return ApiResponse(code=200, message="ok", data={"updated": list(updates.keys())})


# ============================================================
# 4. RAG 全局管理
# ============================================================

@router.get("/admin/v2/rag/documents")
def v2_list_all_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str = Query("", max_length=20),
    admin: User = Depends(get_current_admin_user),
):
    """查看所有用户的知识库文档。"""
    db = SessionLocal()
    try:
        q = db.query(KnowledgeDocument)
        if status:
            q = q.filter(KnowledgeDocument.processing_status == status)

        total = q.count()
        docs = q.order_by(KnowledgeDocument.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()

        # 批量查询用户名
        user_ids = list(set(d.user_id for d in docs if d.user_id))
        users = {}
        if user_ids:
            user_rows = db.query(User).filter(User.id.in_(user_ids)).all()
            users = {u.id: u.username for u in user_rows}

        return ApiResponse(code=200, message="ok", data={
            "total": total,
            "page": page,
            "page_size": page_size,
            "documents": [
                {
                    "id": d.id,
                    "name": d.name,
                    "file_type": d.file_type,
                    "file_size": d.file_size or 0,
                    "status": d.status,
                    "processing_status": d.processing_status,
                    "chunk_count": d.chunk_count or 0,
                    "user_id": d.user_id,
                    "username": users.get(d.user_id, "未知"),
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                }
                for d in docs
            ],
        })
    finally:
        db.close()


@router.get("/admin/v2/rag/stats")
def v2_rag_stats(admin: User = Depends(get_current_admin_user)):
    """RAG 知识库全局统计（所有用户）。"""
    from app.services.knowledge_service import get_knowledge_stats
    return ApiResponse(code=200, message="ok", data=get_knowledge_stats())


@router.delete("/admin/v2/rag/documents/{doc_id}")
def v2_delete_document(
    doc_id: int,
    admin: User = Depends(get_current_admin_user),
):
    """删除指定知识库文档（所有用户）。"""
    from app.services.knowledge_service import delete_document
    success = delete_document(doc_id=doc_id)
    if not success:
        raise HTTPException(status_code=404, detail="文档不存在")
    _record_admin_event(
        admin=admin, event_code="admin.rag.deleted", message="知识库文档已删除",
        detail={"document_id": doc_id}, resource_type="knowledge_document", resource_id=doc_id,
    )
    return ApiResponse(code=200, message="ok", data={"deleted_id": doc_id})


@router.post("/admin/v2/rag/documents/upload")
def v2_upload_document(
    file: UploadFile = File(...),
    user_id: int = Query(0, ge=0, description="目标用户 ID，0 表示上传到管理员自己的账号"),
    admin: User = Depends(get_current_admin_user),
):
    """管理员代上传文档到指定用户的知识库。

    支持 PDF / TXT / Markdown 格式。
    同步处理：解析 → 分块 → 向量化 → 存储。

    请求: multipart/form-data
        file: 文档文件（.pdf / .txt / .md）
        user_id: 目标用户 ID（可选，默认上传到管理员自己）

    返回: 创建的文档信息
    """
    from app.services.knowledge_service import upload_document

    target_user_id = user_id if user_id > 0 else admin.id

    raw_bytes = file.file.read()
    filename = file.filename or "untitled.txt"

    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="文件不能为空")

    # 验证目标用户存在
    db = SessionLocal()
    try:
        target_user = db.query(User).filter(User.id == target_user_id).first()
        if not target_user:
            raise HTTPException(status_code=404, detail=f"用户不存在: id={target_user_id}")
    finally:
        db.close()

    # 验证文件类型
    ALLOWED_TYPES = {"txt", "md", "pdf"}
    if not filename or "." not in filename:
        raise HTTPException(status_code=400, detail=f"无法识别的文件类型（缺少扩展名）: {filename}")
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型: .{ext}，支持: {', '.join(sorted(ALLOWED_TYPES))}",
        )

    try:
        logger.info("[admin-rag] upload target_user_id=%d filename=%s type=%s size=%d",
                    target_user_id, filename, ext, len(raw_bytes))

        kd = upload_document(
            user_id=target_user_id,
            file_name=filename,
            raw_bytes=raw_bytes,
            file_type=ext,
            file_path=filename,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("[admin-rag] upload failed: %s", e)
        raise HTTPException(status_code=500, detail=f"上传失败: {e}")

    _record_admin_event(
        admin=admin, event_code="admin.rag.uploaded", message="知识库文档已上传",
        detail={"target_user_id": target_user_id, "file_type": ext, "file_size": len(raw_bytes)},
        subject_user_id=target_user_id, resource_type="knowledge_document", resource_id=kd.id,
    )
    return ApiResponse(code=200, message="ok", data={
        "id": kd.id,
        "name": kd.name,
        "file_type": kd.file_type,
        "file_size": kd.file_size or 0,
        "processing_status": getattr(kd, "processing_status", "completed"),
        "chunk_count": kd.chunk_count,
        "created_at": kd.created_at.isoformat() if kd.created_at else None,
    })


@router.get("/admin/v2/rag/documents/{doc_id}/chunks")
def v2_document_chunks(
    doc_id: int,
    limit: int = Query(50, ge=1, le=200, description="返回的最大分块数"),
    admin: User = Depends(get_current_admin_user),
):
    """查看指定文档的分块内容预览（管理员可查看所有用户文档）。"""
    from app.db.models import DocumentChunk, KnowledgeDocument

    db = SessionLocal()
    try:
        kd = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == doc_id).first()
        if kd is None:
            raise HTTPException(status_code=404, detail=f"文档不存在: id={doc_id}")

        if not kd.document_id:
            return ApiResponse(code=200, message="ok", data={
                "doc_name": kd.name,
                "total_chunks": 0,
                "chunks": [],
            })

        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id_fk == kd.document_id)
            .order_by(DocumentChunk.id)
            .limit(limit)
            .all()
        )

        return ApiResponse(code=200, message="ok", data={
            "doc_name": kd.name,
            "total_chunks": kd.chunk_count or 0,
            "chunks": [
                {
                    "index": c.id,
                    "content": c.content[:500] if c.content else "",
                    "char_count": len(c.content) if c.content else 0,
                }
                for c in chunks
            ],
        })
    finally:
        db.close()


# ============================================================
# 5. Tool 全局管理
# ============================================================

@router.get("/admin/v2/tools")
def v2_list_tools(admin: User = Depends(get_current_admin_user)):
    """列出当前可用的内置和自定义 Tool；逻辑删除项不返回。"""
    tools = list_tool_metadata()
    return ApiResponse(code=200, message="ok", data={
        "tools": tools,
        "total": len(tools),
    })


@router.post("/admin/v2/tools")
def v2_create_tool(
    body: dict,
    admin: User = Depends(get_current_admin_user),
):
    """创建自定义 Tool，并记录管理员操作事件。"""
    db = SessionLocal()
    try:
        try:
            result = create_custom_tool(body, updated_by=admin.id, db=db)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        _record_admin_event(
            admin=admin,
            event_code="admin.tool.created",
            message="自定义 Tool 已创建",
            detail={
                "display_name": result.get("display_name"),
                "parameter_count": len(result.get("params") or result.get("parameters") or []),
                "tag_count": len(result.get("tags") or []),
                "webhook_configured": bool(result.get("webhook_configured")),
            },
            resource_type="tool",
            resource_id=result["name"],
            db=db,
        )
        db.commit()
        return ApiResponse(code=200, message="ok", data=result)
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("[admin-tool] create failed: %s", exc)
        raise HTTPException(status_code=500, detail="创建 Tool 失败") from exc
    finally:
        db.close()


@router.post("/admin/v2/tools/upload")
def v2_upload_tool(
    file: UploadFile = File(...),
    admin: User = Depends(get_current_admin_user),
):
    """通过 Markdown front matter 创建自定义 Tool。"""
    raw_bytes = file.file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="文件不能为空")

    db = SessionLocal()
    try:
        try:
            result = create_tool_from_markdown(raw_bytes, updated_by=admin.id, db=db)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        _record_admin_event(
            admin=admin,
            event_code="admin.tool.created",
            message="通过 Markdown 创建自定义 Tool",
            detail={
                "source": "markdown",
                "filename": (file.filename or "")[:255],
                "parameter_count": len(result.get("params") or result.get("parameters") or []),
                "tag_count": len(result.get("tags") or []),
                "webhook_configured": bool(result.get("webhook_configured")),
            },
            resource_type="tool",
            resource_id=result["name"],
            db=db,
        )
        db.commit()
        return ApiResponse(code=200, message="ok", data=result)
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("[admin-tool] markdown upload failed: %s", exc)
        raise HTTPException(status_code=500, detail="上传 Tool 失败") from exc
    finally:
        db.close()


@router.put("/admin/v2/tools/{tool_name}")
def v2_update_tool(
    tool_name: str,
    body: dict,
    admin: User = Depends(get_current_admin_user),
):
    """更新自定义 Tool；内置 Tool 仅允许更新生命周期状态。"""
    db = SessionLocal()
    try:
        state = get_tool_state(tool_name, db=db)
        if not state["exists"]:
            raise HTTPException(status_code=404, detail="Tool 不存在")
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="请求体必须是对象")

        previous_status = state["status"]
        try:
            if state["builtin"]:
                if set(body) != {"status"}:
                    raise ValueError("内置 Tool 仅支持修改状态")
                result = set_tool_status(tool_name, body["status"], updated_by=admin.id, db=db)
            else:
                result = update_custom_tool(tool_name, body, updated_by=admin.id, db=db)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        current_status = result.get("status", previous_status)
        if current_status != previous_status:
            _record_admin_event(
                admin=admin,
                event_code="admin.tool.status_changed",
                message="Tool 状态已变更",
                detail={"from": previous_status, "to": current_status},
                resource_type="tool",
                resource_id=tool_name,
                db=db,
            )
        changed_fields = sorted(key for key in body if key != "status")
        if changed_fields:
            _record_admin_event(
                admin=admin,
                event_code="admin.tool.updated",
                message="Tool 配置已更新",
                detail={"fields": changed_fields},
                resource_type="tool",
                resource_id=tool_name,
                db=db,
            )
        db.commit()
        return ApiResponse(code=200, message="ok", data=result)
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("[admin-tool] update failed: %s", exc)
        raise HTTPException(status_code=500, detail="更新 Tool 失败") from exc
    finally:
        db.close()


@router.delete("/admin/v2/tools/{tool_name}")
def v2_delete_tool(
    tool_name: str,
    admin: User = Depends(get_current_admin_user),
):
    """逻辑删除内置或自定义 Tool，不物理删除配置记录。"""
    db = SessionLocal()
    try:
        state = get_tool_state(tool_name, db=db)
        if not state["exists"]:
            raise HTTPException(status_code=404, detail="Tool 不存在")
        if state["status"] == "deleted":
            return ApiResponse(code=200, message="ok", data={
                "name": tool_name, "status": "deleted", "deleted": True,
            })

        try:
            result = delete_tool(tool_name, deleted_by=admin.id, db=db)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        _record_admin_event(
            admin=admin,
            event_code="admin.tool.deleted",
            message="Tool 已逻辑删除",
            detail={"previous_status": state["status"], "builtin": state["builtin"]},
            resource_type="tool",
            resource_id=tool_name,
            db=db,
        )
        db.commit()
        return ApiResponse(code=200, message="ok", data={
            **result, "deleted": True,
        })
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("[admin-tool] delete failed: %s", exc)
        raise HTTPException(status_code=500, detail="删除 Tool 失败") from exc
    finally:
        db.close()


# ============================================================
# 6. 系统日志
# ============================================================

def _security_status(action: str | None) -> str:
    return {"BLOCK": "rejected", "REDACT": "partial", "MONITOR": "success", "PASS": "success"}.get(
        (action or "").upper(), "failed"
    )


def _log_queries(db, *, since: datetime | None, until: datetime | None,
                 category: str, event_code: str, severity: str, status: str,
                 actor_user_id: int, subject_user_id: int, resource_type: str,
                 resource_id: str, request_id: str, trace_id: str, keyword: str,
                 log_type: str, user_id: int):
    """构造 system_logs/security_logs 的一致筛选条件。"""
    system_q = db.query(SystemLog)
    security_q = db.query(SecurityLog)
    if since:
        system_q = system_q.filter(SystemLog.occurred_at >= since)
        security_q = security_q.filter(SecurityLog.created_at >= since)
    if until:
        system_q = system_q.filter(SystemLog.occurred_at <= until)
        security_q = security_q.filter(SecurityLog.created_at <= until)

    if category:
        system_q = system_q.filter(SystemLog.category == category)
        if category != "security":
            security_q = security_q.filter(SecurityLog.risk_type == category)
    if event_code:
        system_q = system_q.filter(SystemLog.event_code == event_code)
        security_q = security_q.filter(SecurityLog.risk_type == event_code)
    if severity:
        system_q = system_q.filter(SystemLog.severity == severity)
        security_q = security_q.filter(SecurityLog.risk_level == severity)
    if status:
        system_q = system_q.filter(SystemLog.status == status)
        actions = [action for action in ("BLOCK", "REDACT", "MONITOR", "PASS")
                   if _security_status(action) == status]
        security_q = security_q.filter(SecurityLog.action.in_(actions)) if actions else security_q.filter(SecurityLog.id == -1)
    if actor_user_id > 0:
        system_q = system_q.filter(SystemLog.actor_user_id == actor_user_id)
        security_q = security_q.filter(SecurityLog.user_id == actor_user_id)
    if subject_user_id > 0:
        system_q = system_q.filter(SystemLog.subject_user_id == subject_user_id)
        security_q = security_q.filter(SecurityLog.id == -1)
    if resource_type:
        system_q = system_q.filter(SystemLog.resource_type == resource_type)
        security_q = security_q.filter(SecurityLog.id == -1)
    if resource_id:
        system_q = system_q.filter(SystemLog.resource_id == resource_id)
        security_q = security_q.filter(SecurityLog.id == -1)
    if request_id:
        system_q = system_q.filter(SystemLog.request_id == request_id)
        security_q = security_q.filter(SecurityLog.id == -1)
    if trace_id:
        system_q = system_q.filter(SystemLog.trace_id == trace_id)
        security_q = security_q.filter(SecurityLog.id == -1)
    if keyword:
        pattern = f"%{keyword}%"
        system_q = system_q.filter(or_(
            SystemLog.message.ilike(pattern), SystemLog.event_code.ilike(pattern),
            SystemLog.resource_type.ilike(pattern), SystemLog.resource_id.ilike(pattern),
        ))
        security_q = security_q.filter(or_(
            SecurityLog.content.ilike(pattern), SecurityLog.risk_type.ilike(pattern),
            SecurityLog.detail.ilike(pattern),
        ))
    if log_type:
        system_q = system_q.filter(or_(SystemLog.category == log_type, SystemLog.event_code == log_type))
        security_q = security_q.filter(SecurityLog.risk_type == log_type)
    if user_id > 0:
        system_q = system_q.filter(or_(SystemLog.actor_user_id == user_id,
                                       SystemLog.subject_user_id == user_id))
        security_q = security_q.filter(SecurityLog.user_id == user_id)
    return system_q, security_q


def _serialize_system_log(row: SystemLog, users: dict[int, str]) -> dict:
    actor_name = row.actor_username_snapshot or users.get(row.actor_user_id, "未知")
    return {
        "id": f"system:{row.id}", "source": "system", "source_id": row.id,
        "occurred_at": row.occurred_at.isoformat() if row.occurred_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "category": row.category, "event_code": row.event_code,
        "severity": row.severity, "status": row.status, "message": row.message,
        "detail": row.detail, "actor_user_id": row.actor_user_id,
        "actor_username": actor_name, "subject_user_id": row.subject_user_id,
        "subject_username": users.get(row.subject_user_id, "未知") if row.subject_user_id else None,
        "resource_type": row.resource_type, "resource_id": row.resource_id,
        "request_id": row.request_id, "trace_id": row.trace_id, "session_id": row.session_id,
        "http_method": row.http_method, "http_path": row.http_path,
        "duration_ms": row.duration_ms, "error_code": row.error_code,
        # Legacy aliases keep older consumers from breaking.
        "user_id": row.actor_user_id, "username": actor_name,
    }


def _serialize_security_log(row: SecurityLog, users: dict[int, str]) -> dict:
    detail = row.detail
    if isinstance(detail, str):
        try:
            detail = json.loads(detail)
        except (TypeError, ValueError):
            pass
    username = users.get(row.user_id, "未知") if row.user_id else "未知"
    safe_content, _ = filter_sensitive_info(row.content or "")
    return {
        "id": f"security:{row.id}", "source": "security", "source_id": row.id,
        "occurred_at": row.created_at.isoformat() if row.created_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "category": "security", "event_code": row.risk_type,
        "severity": row.risk_level, "status": _security_status(row.action),
        "message": safe_content or row.risk_type, "detail": detail,
        "actor_user_id": row.user_id, "actor_username": username,
        "subject_user_id": row.user_id, "subject_username": username,
        "resource_type": "security_event", "resource_id": str(row.id),
        "request_id": None, "trace_id": None, "session_id": None,
        "http_method": None, "http_path": None, "duration_ms": None, "error_code": None,
        # Existing security-log fields are retained for compatibility.
        "user_id": row.user_id, "username": username, "risk_type": row.risk_type,
        "risk_level": row.risk_level, "content": safe_content, "action": row.action,
    }


def _load_log_users(db, system_rows, security_rows) -> dict[int, str]:
    ids = {row.actor_user_id for row in system_rows if row.actor_user_id}
    ids.update(row.subject_user_id for row in system_rows if row.subject_user_id)
    ids.update(row.user_id for row in security_rows if row.user_id)
    if not ids:
        return {}
    return {user.id: user.username for user in db.query(User).filter(User.id.in_(ids)).all()}


def _parse_log_id(log_id: str) -> tuple[str, int]:
    if ":" in log_id:
        source, raw_id = log_id.split(":", 1)
    else:
        source, raw_id = "system", log_id
    if source not in {"system", "security"} or not raw_id.isdigit() or int(raw_id) <= 0:
        raise HTTPException(status_code=400, detail="日志 ID 格式应为 system:<id> 或 security:<id>")
    return source, int(raw_id)


@router.get("/admin/v2/logs")
def v2_list_logs(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    days: int = Query(7, ge=1, le=365), log_type: str = Query("", max_length=30),
    user_id: int = Query(0, ge=0), category: str = Query("", max_length=30),
    event_code: str = Query("", max_length=100), severity: str = Query("", max_length=10),
    status: str = Query("", max_length=20), actor_user_id: int = Query(0, ge=0),
    subject_user_id: int = Query(0, ge=0), resource_type: str = Query("", max_length=50),
    resource_id: str = Query("", max_length=255), request_id: str = Query("", max_length=64),
    trace_id: str = Query("", max_length=64), keyword: str = Query("", max_length=100),
    date_from: datetime | None = Query(None), date_to: datetime | None = Query(None),
    admin: User = Depends(get_current_admin_user),
):
    """统一分页查询 system_logs 和 security_logs。"""
    db = SessionLocal()
    try:
        since = date_from or (datetime.now() - timedelta(days=days))
        system_q, security_q = _log_queries(
            db, since=since, until=date_to, category=category, event_code=event_code,
            severity=severity, status=status, actor_user_id=actor_user_id,
            subject_user_id=subject_user_id, resource_type=resource_type,
            resource_id=resource_id, request_id=request_id, trace_id=trace_id,
            keyword=keyword, log_type=log_type, user_id=user_id,
        )
        system_total, security_total = system_q.count(), security_q.count()
        take = (page - 1) * page_size + page_size
        system_rows = system_q.order_by(SystemLog.occurred_at.desc(), SystemLog.id.desc()).limit(take).all()
        security_rows = security_q.order_by(SecurityLog.created_at.desc(), SecurityLog.id.desc()).limit(take).all()
        users = _load_log_users(db, system_rows, security_rows)
        combined = [_serialize_system_log(row, users) for row in system_rows]
        combined.extend(_serialize_security_log(row, users) for row in security_rows)
        combined.sort(key=lambda row: (row.get("occurred_at") or "", row.get("id") or ""), reverse=True)
        offset = (page - 1) * page_size
        return ApiResponse(code=200, message="ok", data={
            "total": system_total + security_total, "system_total": system_total,
            "security_total": security_total, "page": page, "page_size": page_size,
            "logs": combined[offset:offset + page_size],
        })
    finally:
        db.close()


@router.get("/admin/v2/logs/stats")
def v2_log_stats(
    days: int = Query(7, ge=1, le=365), log_type: str = Query("", max_length=30),
    user_id: int = Query(0, ge=0), category: str = Query("", max_length=30),
    event_code: str = Query("", max_length=100), severity: str = Query("", max_length=10),
    status: str = Query("", max_length=20), actor_user_id: int = Query(0, ge=0),
    subject_user_id: int = Query(0, ge=0), resource_type: str = Query("", max_length=50),
    resource_id: str = Query("", max_length=255), request_id: str = Query("", max_length=64),
    trace_id: str = Query("", max_length=64), keyword: str = Query("", max_length=100),
    date_from: datetime | None = Query(None), date_to: datetime | None = Query(None),
    admin: User = Depends(get_current_admin_user),
):
    """返回统一日志的总数和分类统计。"""
    db = SessionLocal()
    try:
        system_q, security_q = _log_queries(
            db, since=date_from or (datetime.now() - timedelta(days=days)), until=date_to,
            category=category, event_code=event_code, severity=severity, status=status,
            actor_user_id=actor_user_id, subject_user_id=subject_user_id,
            resource_type=resource_type, resource_id=resource_id, request_id=request_id,
            trace_id=trace_id, keyword=keyword, log_type=log_type, user_id=user_id,
        )
        system_rows, security_rows = system_q.all(), security_q.all()
        users = _load_log_users(db, system_rows, security_rows)
        normalized = [_serialize_system_log(row, users) for row in system_rows]
        normalized.extend(_serialize_security_log(row, users) for row in security_rows)
        by_category, by_severity, by_status = {}, {}, {}
        for row in normalized:
            by_category[row["category"]] = by_category.get(row["category"], 0) + 1
            by_severity[row["severity"]] = by_severity.get(row["severity"], 0) + 1
            by_status[row["status"]] = by_status.get(row["status"], 0) + 1
        return ApiResponse(code=200, message="ok", data={
            "total": len(normalized), "system_total": len(system_rows),
            "security_total": len(security_rows), "by_category": by_category,
            "by_severity": by_severity, "by_status": by_status,
        })
    finally:
        db.close()


@router.get("/admin/v2/logs/{log_id}")
def v2_log_detail(log_id: str, admin: User = Depends(get_current_admin_user)):
    """查询单条统一日志详情。"""
    source, row_id = _parse_log_id(log_id)
    db = SessionLocal()
    try:
        if source == "system":
            row = db.query(SystemLog).filter(SystemLog.id == row_id).first()
            if row is None:
                raise HTTPException(status_code=404, detail="日志不存在")
            security_rows = []
            users = _load_log_users(db, [row], security_rows)
            return ApiResponse(code=200, message="ok", data=_serialize_system_log(row, users))
        row = db.query(SecurityLog).filter(SecurityLog.id == row_id).first()
        if row is None:
            raise HTTPException(status_code=404, detail="日志不存在")
        users = _load_log_users(db, [], [row])
        return ApiResponse(code=200, message="ok", data=_serialize_security_log(row, users))
    finally:
        db.close()
