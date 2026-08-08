"""User Feedback API：用户反馈学习闭环。

Phase 10-21 v2:
    - POST /api/feedback           提交反馈（含结构化数据）
    - GET  /api/feedback/problems   获取 Bad Case 列表
    - GET  /api/feedback/stats      获取反馈统计
    - POST /api/feedback/analyze    触发反馈分析
    - GET  /api/feedback/bad-cases  Bad Case 库查询

关联: AgentEvaluation → Bad Case → Prompt 优化
"""
from fastapi import APIRouter, Depends, HTTPException

from app.db.models import User
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.services.user_feedback_service import (
    save_feedback,
    submit_feedback,
    get_feedback,
    get_user_feedback_stats,
    get_combined_score,
    analyze_feedback,
    get_bad_cases,
)

logger = get_logger(__name__)
router = APIRouter()


# ============================================================
# POST /api/feedback — 提交用户反馈
# ============================================================
@router.post("/feedback", status_code=201)
def api_submit_feedback(
    payload: dict,
    current_user: User = Depends(get_current_user),
):
    """提交用户反馈（v2 增强版）。

    Body:
        trace_id:  int        Agent 执行轨迹 ID (必填)
        rating:    int        评分 1-5 (必填)
        comment:   str        评价文字
        feedback:  str        结构化反馈 JSON
        source:    str        来源 (user/auto/admin, 默认 user)

    流程: User Rating → Feedback → [Evaluation] → Bad Case → Prompt 优化
    """
    trace_id = payload.get("trace_id")
    rating = payload.get("rating")

    if not trace_id or rating is None:
        raise HTTPException(status_code=400,
                            detail="trace_id 和 rating 为必填字段")

    if not isinstance(rating, int) or rating < 1 or rating > 5:
        raise HTTPException(status_code=400,
                            detail="rating 必须是 1-5 的整数")

    result = save_feedback(
        trace_id=trace_id,
        user_id=current_user.id,
        rating=rating,
        comment=payload.get("comment", ""),
        feedback=payload.get("feedback"),
        source=payload.get("source", "user"),
    )
    if result is None:
        raise HTTPException(status_code=400,
                            detail="提交反馈失败（trace 不存在或参数无效）")

    return {"message": "反馈提交成功", "feedback": result}


# ============================================================
# GET /api/feedback/problems — 获取 Bad Case 列表
# ============================================================
@router.get("/feedback/problems")
def api_bad_cases(
    limit: int = 20,
    min_rating: int | None = None,
    max_ai_score: int | None = None,
    current_user: User = Depends(get_current_user),
):
    """获取 Bad Case 列表（低评分 / 低评测分）。

    Query:
        limit:        返回数量上限 (默认 20)
        min_rating:   用户评分上限 (默认 2)
        max_ai_score: AI 评测分上限 (默认 4)
    """
    cases = get_bad_cases(
        limit=limit,
        min_rating=min_rating,
        max_ai_score=max_ai_score,
        user_id=current_user.id,
    )
    return {
        "bad_cases": cases,
        "count": len(cases),
    }


# ============================================================
# GET /api/feedback/bad-cases — Bad Case 库全量查询
# ============================================================
@router.get("/feedback/bad-cases")
def api_all_bad_cases(
    limit: int = 50,
    min_rating: int | None = None,
    max_ai_score: int | None = None,
    current_user: User = Depends(get_current_user),
):
    """获取 Bad Case 库全量（管理端用）。"""
    cases = get_bad_cases(
        limit=limit,
        min_rating=min_rating,
        max_ai_score=max_ai_score,
    )
    return {
        "bad_cases": cases,
        "count": len(cases),
    }


# ============================================================
# GET /api/feedback/stats — 当前用户反馈统计
# ============================================================
@router.get("/feedback/stats")
def api_feedback_stats(
    current_user: User = Depends(get_current_user),
):
    """获取当前用户的反馈统计数据。"""
    result = get_user_feedback_stats(user_id=current_user.id)
    return result


# ============================================================
# POST /api/feedback/analyze — 触发反馈分析
# ============================================================
@router.post("/feedback/analyze")
def api_analyze_feedback(
    payload: dict | None = None,
    current_user: User = Depends(get_current_user),
):
    """触发反馈分析：交叉用户评分 + AI 评测数据。

    Body (可选):
        user_id:    int  用户范围 (默认当前用户)
        days:       int  分析天数范围 (默认 30)
    """
    payload = payload or {}
    from datetime import datetime, timedelta

    days = payload.get("days", 30)
    end_time = datetime.now()
    start_time = end_time - timedelta(days=days)

    target_user = payload.get("user_id", current_user.id)

    result = analyze_feedback(
        start_time=start_time,
        end_time=end_time,
        user_id=target_user,
    )
    if result is None:
        raise HTTPException(status_code=500, detail="分析失败")
    return result


# ============================================================
# GET /api/feedback/{trace_id} — 查询特定反馈
# ============================================================
@router.get("/feedback/{trace_id}")
def api_get_feedback(
    trace_id: int,
    current_user: User = Depends(get_current_user),
):
    """查询用户对某次对话的评价。"""
    result = get_feedback(trace_id=trace_id, user_id=current_user.id)
    if result is None:
        raise HTTPException(status_code=404, detail="未找到评价")
    return result


# ============================================================
# GET /api/feedback/{trace_id}/combined — 人机综合评分
# ============================================================
@router.get("/feedback/{trace_id}/combined")
def api_combined_score(
    trace_id: int,
    current_user: User = Depends(get_current_user),
):
    """获取人机综合评分。"""
    result = get_combined_score(trace_id=trace_id)
    if result is None:
        raise HTTPException(status_code=404, detail="暂无评分数据")
    return result
