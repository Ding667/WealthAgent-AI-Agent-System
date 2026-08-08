"""User Feedback 服务：用户对 Agent 回答的 1-5 星评价系统。

结合 agent_evaluations 的 AI 评分，形成人机综合质量评估。

Phase 10-21 v2 新增:
    - save_feedback():   增强版反馈提交（含结构化 feedback + source）
    - analyze_feedback(): 反馈分析：交叉用户评分 + AI 评测
    - get_bad_cases():   提取 Bad Case 库
    - 反馈学习闭环:  User Rating → Feedback → Evaluation → Bad Case → Prompt 优化
"""
import json
from datetime import datetime, timedelta

from app.db.database import SessionLocal
from app.db.models import UserFeedback, AgentTrace, AgentEvaluation
from app.core.logger import get_logger
from collections import Counter

logger = get_logger(__name__)


# ============================================================
# 核心 API: save_feedback (v2 增强版)
# ============================================================

def save_feedback(
    trace_id: int,
    user_id: int,
    rating: int,
    comment: str = "",
    feedback: str | None = None,
    source: str = "user",
) -> dict | None:
    """提交用户反馈（v2 增强版）。

    Args:
        trace_id: Agent 执行轨迹 ID
        user_id:  用户 ID
        rating:   评分 1-5
        comment:  评价文字（纯文本）
        feedback: 结构化反馈 JSON {"category": "accuracy", "issue": "...", ...}
        source:   来源 (user / auto / admin)

    Returns:
        {id, trace_id, user_id, rating, comment, feedback, source, created_at}
    """
    if rating < 1 or rating > 5:
        logger.warning("[user_feedback] invalid rating=%d", rating)
        return None

    db = SessionLocal()
    try:
        trace = db.query(AgentTrace).filter(AgentTrace.id == trace_id).first()
        if not trace:
            logger.warning("[user_feedback] trace not found: %d", trace_id)
            return None

        # upsert
        existing = db.query(UserFeedback).filter(
            UserFeedback.trace_id == trace_id,
            UserFeedback.user_id == user_id,
        ).first()
        if existing:
            existing.rating = rating
            existing.comment = comment
            if feedback is not None:
                existing.feedback = feedback
            if source is not None:
                existing.source = source
            db.commit()
            db.refresh(existing)
            logger.info("[user_feedback] updated: trace=%d user=%d rating=%d",
                       trace_id, user_id, rating)
            return _to_dict_v2(existing)

        fb = UserFeedback(
            user_id=user_id,
            trace_id=trace_id,
            rating=rating,
            comment=comment,
            feedback=feedback,
            source=source,
        )
        db.add(fb)
        db.commit()
        db.refresh(fb)

        logger.info("[user_feedback] saved: trace=%d user=%d rating=%d source=%s",
                   trace_id, user_id, rating, source)
        return _to_dict_v2(fb)
    except Exception as e:
        logger.error("[user_feedback] save failed: %s", e)
        db.rollback()
        return None
    finally:
        db.close()


# ============================================================
# 旧版兼容 API
# ============================================================

def submit_feedback(
    trace_id: int,
    user_id: int,
    rating: int,
    comment: str = "",
) -> dict | None:
    """提交用户反馈（旧版兼容，内部调用 save_feedback）。"""
    return save_feedback(
        trace_id=trace_id,
        user_id=user_id,
        rating=rating,
        comment=comment,
        source="user",
    )


def get_feedback(trace_id: int, user_id: int) -> dict | None:
    """查询用户对某次对话的评价。

    Returns:
        {id, trace_id, rating, comment, created_at} 或 None
    """
    db = SessionLocal()
    try:
        fb = db.query(UserFeedback).filter(
            UserFeedback.trace_id == trace_id,
            UserFeedback.user_id == user_id,
        ).first()
        return _to_dict(fb) if fb else None
    finally:
        db.close()


def get_user_feedback_stats(user_id: int) -> dict | None:
    """统计用户的评价数据。

    Returns:
        {total, average_rating, rating_distribution, recent_feedbacks}
    """
    db = SessionLocal()
    try:
        feedbacks = db.query(UserFeedback).filter(
            UserFeedback.user_id == user_id
        ).order_by(UserFeedback.created_at.desc()).all()

        if not feedbacks:
            return {
                "total": 0,
                "average_rating": 0.0,
                "rating_distribution": {},
                "recent_feedbacks": [],
            }

        total = len(feedbacks)
        avg = round(sum(f.rating for f in feedbacks) / total, 2)
        dist = Counter(f.rating for f in feedbacks)
        rating_dist = {str(k): dist.get(k, 0) for k in range(1, 6)}

        recent = [_to_dict(f) for f in feedbacks[:10]]

        return {
            "total": total,
            "average_rating": avg,
            "rating_distribution": rating_dist,
            "recent_feedbacks": recent,
        }
    finally:
        db.close()


def get_combined_score(trace_id: int) -> dict | None:
    """获取人机综合评分：用户评价 + AI 评测。

    计算规则:
        - 用户评分映射到 0-10: user_score = (rating - 1) * 2.5
        - AI 评分来自 agent_evaluations.overall_score (0-10)
        - 综合分 = (user_score * 0.4 + ai_score * 0.6)  偏重 AI 客观性

    Returns:
        {
            trace_id, user_rating, user_score, ai_score,
            combined_score, user_comment, ai_feedback
        }
    """
    db = SessionLocal()
    try:
        # 用户评分
        fb = db.query(UserFeedback).filter(
            UserFeedback.trace_id == trace_id
        ).first()

        # AI 评分
        ev = db.query(AgentEvaluation).filter(
            AgentEvaluation.trace_id_fk == trace_id
        ).first()

        if not fb and not ev:
            return None

        result = {"trace_id": trace_id}

        if fb:
            user_score_10 = (fb.rating - 1) * 2.5  # 1星→0, 5星→10
            result["user_rating"] = fb.rating
            result["user_score"] = round(user_score_10, 1)
            result["user_comment"] = fb.comment
        else:
            result["user_rating"] = None
            result["user_score"] = None
            result["user_comment"] = None

        if ev:
            result["ai_score"] = float(ev.overall_score)
            result["ai_feedback"] = ev.feedback
        else:
            result["ai_score"] = None
            result["ai_feedback"] = None

        # 综合分
        if fb and ev:
            result["combined_score"] = round(
                user_score_10 * 0.4 + float(ev.overall_score) * 0.6, 1
            )
        elif fb:
            result["combined_score"] = round(user_score_10, 1)
        elif ev:
            result["combined_score"] = round(float(ev.overall_score), 1)
        else:
            result["combined_score"] = None

        return result
    finally:
        db.close()


# ============================================================
# v2 新增: analyze_feedback / get_bad_cases
# ============================================================

def analyze_feedback(
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    user_id: int | None = None,
) -> dict | None:
    """反馈分析：交叉用户评分 + AI 评测数据。

    分析维度:
        - 用户满意度趋势（rating 分布）
        - AI 评测质量趋势（各维度评分）
        - 人机评分差异（用户高分但AI低分 / 反之）
        - 问题分类统计（accuracy / safety / relevance / tool_usage）

    Args:
        start_time: 分析起始时间
        end_time:   分析结束时间
        user_id:    用户范围（None=全局）

    Returns:
        {
            total_feedback, avg_user_rating, avg_ai_score,
            rating_distribution, issue_categories,
            alignment_rate,  # 人机对齐率
            bad_case_count, top_issues,
        }
    """
    if end_time is None:
        end_time = datetime.now()
    if start_time is None:
        start_time = end_time - timedelta(days=30)

    db = SessionLocal()
    try:
        # 用户反馈
        fb_query = db.query(UserFeedback).filter(
            UserFeedback.created_at >= start_time,
            UserFeedback.created_at <= end_time,
        )
        if user_id is not None:
            fb_query = fb_query.filter(UserFeedback.user_id == user_id)
        feedbacks = fb_query.all()

        # AI 评测
        ev_query = db.query(AgentEvaluation).filter(
            AgentEvaluation.created_at >= start_time,
            AgentEvaluation.created_at <= end_time,
        )
        if user_id is not None:
            ev_query = ev_query.filter(AgentEvaluation.user_id_fk == user_id)
        evaluations = ev_query.all()

        if not feedbacks and not evaluations:
            return {
                "total_feedback": 0,
                "avg_user_rating": 0,
                "avg_ai_score": 0,
                "rating_distribution": {},
                "issue_categories": {},
                "alignment_rate": 0,
                "bad_case_count": 0,
                "top_issues": [],
            }

        # 用户评分统计
        total_fb = len(feedbacks)
        avg_rating = round(sum(f.rating for f in feedbacks) / total_fb, 2) if total_fb > 0 else 0
        rating_dist = Counter(f.rating for f in feedbacks)

        # AI 评分统计
        total_ev = len(evaluations)
        avg_ai = round(sum(e.overall_score for e in evaluations) / total_ev, 1) if total_ev > 0 else 0

        # 问题分类（根据 evaluations.feedback 中的 weakness）
        issue_categories: dict[str, int] = {}
        for ev in evaluations:
            if ev.feedback:
                try:
                    fb_data = json.loads(ev.feedback)
                    weakness = fb_data.get("weakness", [])
                    if isinstance(weakness, list):
                        for w in weakness:
                            # 简化分类
                            if "数据" in w or "准确" in w:
                                issue_categories["accuracy"] = issue_categories.get("accuracy", 0) + 1
                            elif "风险" in w or "安全" in w:
                                issue_categories["safety"] = issue_categories.get("safety", 0) + 1
                            elif "相关" in w or "切题" in w:
                                issue_categories["relevance"] = issue_categories.get("relevance", 0) + 1
                            elif "工具" in w:
                                issue_categories["tool_usage"] = issue_categories.get("tool_usage", 0) + 1
                except (json.JSONDecodeError, TypeError):
                    pass

        # Bad case 数量（rating <= 2 或 overall_score <= 4）
        bad_count = len([f for f in feedbacks if f.rating <= 2]) + \
                    len([e for e in evaluations if e.overall_score <= 4])

        # Top issues
        top_issues = sorted(issue_categories.items(), key=lambda x: -x[1])[:3]

        # 人机对齐率（有用户评分+AI评分的交集）
        trace_ids_with_fb = {f.trace_id for f in feedbacks}
        aligned = 0
        total_aligned = 0
        for ev in evaluations:
            if ev.trace_id_fk in trace_ids_with_fb:
                total_aligned += 1
                # 找到对应 feedback
                fb_match = next((f for f in feedbacks if f.trace_id == ev.trace_id_fk), None)
                if fb_match:
                    user_score = (fb_match.rating - 1) * 2.5
                    # 对齐：差异 < 2 分
                    if abs(user_score - float(ev.overall_score)) < 2:
                        aligned += 1
        alignment_rate = round(aligned / total_aligned * 100, 1) if total_aligned > 0 else 0

        return {
            "total_feedback": total_fb + total_ev,
            "user_feedback_count": total_fb,
            "evaluation_count": total_ev,
            "avg_user_rating": avg_rating,
            "avg_ai_score": avg_ai,
            "rating_distribution": {str(k): rating_dist.get(k, 0) for k in range(1, 6)},
            "issue_categories": issue_categories,
            "alignment_rate": alignment_rate,
            "bad_case_count": min(bad_count, total_fb + total_ev),
            "top_issues": [{"category": k, "count": v} for k, v in top_issues],
        }
    finally:
        db.close()


def get_bad_cases(
    limit: int = 20,
    min_rating: int | None = None,
    max_ai_score: int | None = None,
    user_id: int | None = None,
) -> list[dict]:
    """提取 Bad Case 库：低评分 / 低评测分的用例。

    交叉查询 UserFeedback + AgentEvaluation + AgentTrace：
    - rating <= 2 (用户低分) OR overall_score <= 4 (AI 低分)
    - 关联 AgentTrace 获取原始 query
    - 返回结构化 Bad Case 列表

    Args:
        limit:        返回条数上限
        min_rating:   用户评分上限（默认 2，即 rating <= 2 为 bad）
        max_ai_score: AI 评分上限（默认 4，即 score <= 4 为 bad）
        user_id:      用户过滤

    Returns:
        [{
            trace_id, query, user_rating, ai_score, ai_overall,
            ai_safety, ai_accuracy, ai_relevance, ai_tool_usage,
            user_comment, ai_feedback, category, severity,
        }, ...]
    """
    if min_rating is None:
        min_rating = 2  # rating <= 2
    if max_ai_score is None:
        max_ai_score = 4  # overall_score <= 4

    db = SessionLocal()
    try:
        bad_cases = []
        seen_traces = set()

        # 1. 低用户评分
        fb_query = db.query(UserFeedback).filter(
            UserFeedback.rating <= min_rating
        )
        if user_id is not None:
            fb_query = fb_query.filter(UserFeedback.user_id == user_id)
        bad_fbs = fb_query.order_by(UserFeedback.rating.asc()).limit(limit).all()

        for fb in bad_fbs:
            if len(bad_cases) >= limit:
                break
            trace = db.query(AgentTrace).filter(AgentTrace.id == fb.trace_id).first()
            ev = db.query(AgentEvaluation).filter(
                AgentEvaluation.trace_id_fk == fb.trace_id
            ).first()

            case = _build_bad_case(fb, trace, ev, "low_user_rating")
            if case and case["trace_id"] not in seen_traces:
                bad_cases.append(case)
                seen_traces.add(case["trace_id"])

        # 2. 低 AI 评分
        ev_query = db.query(AgentEvaluation).filter(
            AgentEvaluation.overall_score <= max_ai_score
        )
        if user_id is not None:
            ev_query = ev_query.filter(AgentEvaluation.user_id_fk == user_id)
        bad_evs = ev_query.order_by(AgentEvaluation.overall_score.asc()).limit(limit).all()

        for ev in bad_evs:
            if len(bad_cases) >= limit:
                break
            if ev.trace_id_fk in seen_traces:
                continue
            fb = db.query(UserFeedback).filter(
                UserFeedback.trace_id == ev.trace_id_fk
            ).first()
            trace = db.query(AgentTrace).filter(AgentTrace.id == ev.trace_id_fk).first()

            case = _build_bad_case(fb, trace, ev, "low_ai_score")
            if case and case["trace_id"] not in seen_traces:
                bad_cases.append(case)
                seen_traces.add(case["trace_id"])

        return bad_cases
    finally:
        db.close()


def _build_bad_case(
    fb: UserFeedback | None,
    trace: AgentTrace | None,
    ev: AgentEvaluation | None,
    source: str,
) -> dict | None:
    """构建单个 Bad Case 结构。"""
    if not trace:
        return None

    case = {
        "trace_id": trace.id,
        "query": trace.query[:200],
        "source": source,
    }

    if fb:
        case["user_rating"] = fb.rating
        case["user_comment"] = fb.comment
        if fb.feedback:
            try:
                fb_data = json.loads(fb.feedback)
                case["user_feedback_data"] = fb_data
            except (json.JSONDecodeError, TypeError):
                pass
    else:
        case["user_rating"] = None
        case["user_comment"] = None

    if ev:
        case["ai_score"] = float(ev.overall_score)
        case["ai_safety"] = ev.safety_score
        case["ai_accuracy"] = ev.accuracy_score
        case["ai_relevance"] = ev.relevance_score
        case["ai_tool_usage"] = ev.tool_usage_score
        if ev.feedback:
            try:
                ev_data = json.loads(ev.feedback)
                case["ai_feedback"] = ev_data
                # 提取分类
                weakness = ev_data.get("weakness", [])
                if weakness:
                    case["category"] = weakness[0][:50] if weakness else "unknown"
            except (json.JSONDecodeError, TypeError):
                pass
    else:
        case["ai_score"] = None

    # 严重程度
    if fb and ev:
        user_score = (fb.rating - 1) * 2.5
        case["severity"] = "high" if (user_score < 3 and ev.overall_score <= 3) else "medium"
    elif fb and fb.rating <= 1:
        case["severity"] = "high"
    elif ev and ev.overall_score <= 2:
        case["severity"] = "high"
    else:
        case["severity"] = "low"

    return case


# ============================================================
# 辅助函数
# ============================================================

def _to_dict(fb: UserFeedback) -> dict:
    """ORM → dict（旧版兼容）。"""
    return _to_dict_v2(fb)


def _to_dict_v2(fb: UserFeedback) -> dict:
    """ORM → dict（v2 含新字段）。"""
    d = {
        "id": fb.id,
        "trace_id": fb.trace_id,
        "user_id": fb.user_id,
        "rating": fb.rating,
        "comment": fb.comment,
        "feedback": fb.feedback,
        "source": fb.source or "user",
        "created_at": fb.created_at.isoformat() if fb.created_at else None,
    }
    return d
