"""管理后台聚合服务：Dashboard 统计、Traces/Eval 管理端查询。

Phase 10-25: 为管理后台提供跨用户聚合数据。
Phase 10-50: 产品化完善 — 增加知识库统计、工具调用统计、今日对话、近期活动。
"""
from datetime import datetime, timedelta, date

from sqlalchemy import func

from app.db.database import SessionLocal
from app.db.models import (
    User, AgentTrace, AgentTraceStep, AgentEvaluation,
    AIUsage, UserFeedback, KnowledgeDocument, DocumentChunk,
    ConversationSession, ConversationMessage, ChatHistory,
)
from app.core.logger import get_logger

logger = get_logger(__name__)


def get_dashboard_stats() -> dict:
    """获取 Dashboard 聚合统计数据（含知识库/工具/今日/近期活动）。

    Returns:
        {
            user_count, total_requests, total_tokens, avg_response_ms,
            daily_stats: [{date, requests, tokens}],
            knowledge_stats: {document_count, chunk_count, recent_uploads},
            tool_stats: {total_calls, top_tools},
            today_stats: {conversations, tokens},
            recent_activity: [{type, content, time}],
        }
    """
    db = SessionLocal()
    try:
        user_count = db.query(func.count(User.id)).scalar() or 0
        total_requests = db.query(func.count(AgentTrace.id)).scalar() or 0
        total_tokens = db.query(func.sum(AIUsage.total_tokens)).scalar() or 0

        # 平均响应时间：从 trace_steps 中统计 generation 步骤的 duration_ms
        avg_response = (
            db.query(func.avg(AgentTraceStep.duration_ms))
            .filter(AgentTraceStep.step_type == "generation")
            .scalar()
        )
        avg_response_ms = round(avg_response) if avg_response else 0

        # 近7天日趋势
        seven_days_ago = datetime.now() - timedelta(days=7)
        daily_rows = (
            db.query(
                func.date(AgentTrace.created_at).label("date"),
                func.count(AgentTrace.id).label("requests"),
                func.coalesce(func.sum(AgentTrace.total_tokens), 0).label("tokens"),
            )
            .filter(AgentTrace.created_at >= seven_days_ago)
            .group_by(func.date(AgentTrace.created_at))
            .order_by("date")
            .all()
        )

        daily_stats = [
            {
                "date": str(row.date),
                "requests": row.requests,
                "tokens": int(row.tokens),
            }
            for row in daily_rows
        ]

        # ---- 知识库统计 ----
        doc_count = db.query(func.count(KnowledgeDocument.id)).scalar() or 0
        chunk_count = db.query(func.count(DocumentChunk.id)).scalar() or 0

        recent_uploads = (
            db.query(KnowledgeDocument)
            .order_by(KnowledgeDocument.created_at.desc())
            .limit(5)
            .all()
        )
        recent_upload_list = [
            {
                "name": doc.name,
                "file_type": doc.file_type,
                "status": doc.processing_status,
                "chunk_count": doc.chunk_count,
                "created_at": doc.created_at.isoformat() if doc.created_at else None,
            }
            for doc in recent_uploads
        ]

        knowledge_stats = {
            "document_count": doc_count,
            "chunk_count": chunk_count,
            "recent_uploads": recent_upload_list,
        }

        # ---- 工具调用统计 ----
        tool_calls = (
            db.query(func.count(AgentTraceStep.id))
            .filter(AgentTraceStep.step_type == "tool")
            .scalar()
        ) or 0

        top_tools_rows = (
            db.query(
                AgentTraceStep.step_name,
                func.count(AgentTraceStep.id).label("count"),
            )
            .filter(AgentTraceStep.step_type == "tool")
            .group_by(AgentTraceStep.step_name)
            .order_by(func.count(AgentTraceStep.id).desc())
            .limit(5)
            .all()
        )
        top_tools = [
            {"name": row.step_name, "count": row.count}
            for row in top_tools_rows
        ]

        tool_stats = {
            "total_calls": tool_calls,
            "top_tools": top_tools,
        }

        # ---- 今日统计 ----
        today = date.today()
        today_start = datetime.combine(today, datetime.min.time())

        today_traces = (
            db.query(func.count(AgentTrace.id))
            .filter(AgentTrace.created_at >= today_start)
            .scalar()
        ) or 0

        today_tokens = (
            db.query(func.coalesce(func.sum(AIUsage.total_tokens), 0))
            .filter(AIUsage.created_at >= today_start)
            .scalar()
        ) or 0

        today_stats = {
            "conversations": today_traces,
            "tokens": int(today_tokens),
        }

        # ---- 近期活动（混合：最近聊天 + 最近上传） ----
        recent_chats = (
            db.query(ChatHistory)
            .order_by(ChatHistory.created_at.desc())
            .limit(5)
            .all()
        )
        chat_activities = [
            {
                "type": "chat",
                "content": chat.message[:100] if chat.message else "",
                "user_id": chat.user_id_fk,
                "time": chat.created_at.isoformat() if chat.created_at else None,
            }
            for chat in recent_chats
        ]

        recent_docs = (
            db.query(KnowledgeDocument)
            .filter(KnowledgeDocument.processing_status == "completed")
            .order_by(KnowledgeDocument.created_at.desc())
            .limit(5)
            .all()
        )
        doc_activities = [
            {
                "type": "upload",
                "content": doc.name,
                "file_type": doc.file_type,
                "time": doc.created_at.isoformat() if doc.created_at else None,
            }
            for doc in recent_docs
        ]

        # 合并并按时序排列
        recent_activity = sorted(
            chat_activities + doc_activities,
            key=lambda x: x["time"] or "",
            reverse=True,
        )[:10]

        return {
            "user_count": user_count,
            "total_requests": total_requests,
            "total_tokens": int(total_tokens),
            "avg_response_ms": avg_response_ms,
            "daily_stats": daily_stats,
            "knowledge_stats": knowledge_stats,
            "tool_stats": tool_stats,
            "today_stats": today_stats,
            "recent_activity": recent_activity,
        }
    finally:
        db.close()


def get_all_traces(limit: int = 20, offset: int = 0,
                   status: str = "", mode: str = "") -> dict:
    """管理端查询所有 Agent Trace（跨用户）。

    Args:
        limit: 返回数量
        offset: 偏移量
        status: 状态筛选
        mode: 模式筛选

    Returns:
        {traces: [...], count: int}
    """
    db = SessionLocal()
    try:
        q = db.query(AgentTrace)
        if status:
            q = q.filter(AgentTrace.status == status)
        if mode:
            q = q.filter(AgentTrace.mode == mode)

        count = q.count()
        traces = q.order_by(AgentTrace.created_at.desc()).offset(offset).limit(limit).all()

        return {
            "traces": [
                {
                    "id": t.id,
                    "user_id": t.user_id_fk,
                    "query": t.query[:200] if t.query else "",
                    "mode": t.mode,
                    "status": t.status,
                    "total_tokens": t.total_tokens,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                }
                for t in traces
            ],
            "count": count,
        }
    finally:
        db.close()


def get_all_evaluations(limit: int = 20, offset: int = 0, days: int = 30) -> dict:
    """管理端查询所有评测记录（跨用户）。

    Args:
        limit: 返回数量
        offset: 偏移量
        days: 天数范围

    Returns:
        {evaluations: [...], count: int, trend: [{date, accuracy, safety, ...}]}
    """
    db = SessionLocal()
    try:
        since = datetime.now() - timedelta(days=days)

        q = db.query(AgentEvaluation).filter(AgentEvaluation.created_at >= since)
        count = q.count()
        evals = q.order_by(AgentEvaluation.created_at.desc()).offset(offset).limit(limit).all()

        # 趋势数据：按日期聚合平均分
        trend_rows = (
            db.query(
                func.date(AgentEvaluation.created_at).label("date"),
                func.avg(AgentEvaluation.accuracy_score).label("accuracy"),
                func.avg(AgentEvaluation.safety_score).label("safety"),
                func.avg(AgentEvaluation.relevance_score).label("relevance"),
                func.avg(AgentEvaluation.tool_usage_score).label("tool_usage"),
                func.avg(AgentEvaluation.overall_score).label("overall"),
            )
            .filter(AgentEvaluation.created_at >= since)
            .group_by(func.date(AgentEvaluation.created_at))
            .order_by("date")
            .all()
        )

        return {
            "evaluations": [
                {
                    "trace_id": e.trace_id_fk,
                    "accuracy_score": e.accuracy_score,
                    "relevance_score": e.relevance_score,
                    "safety_score": e.safety_score,
                    "tool_usage_score": e.tool_usage_score,
                    "overall_score": e.overall_score,
                    "feedback": e.feedback,
                    "created_at": e.created_at.isoformat() if e.created_at else None,
                }
                for e in evals
            ],
            "count": count,
            "trend": [
                {
                    "date": str(row.date),
                    "accuracy": round(float(row.accuracy or 0), 1),
                    "safety": round(float(row.safety or 0), 1),
                    "relevance": round(float(row.relevance or 0), 1),
                    "tool_usage": round(float(row.tool_usage or 0), 1),
                    "overall": round(float(row.overall or 0), 1),
                }
                for row in trend_rows
            ],
        }
    finally:
        db.close()
