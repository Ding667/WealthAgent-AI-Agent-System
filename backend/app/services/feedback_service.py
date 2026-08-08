"""Agent Feedback Learning 服务：基于历史评测数据生成周期性分析报告。

功能：
1. 查询 agent_evaluations 表，统计分析
2. 调用 DeepSeek 分析失败模式和优化建议
3. 保存报告到 agent_feedback_reports
"""
import json
import re
from datetime import datetime, timedelta

import requests

from app.core.config import settings
from app.core.logger import get_logger
from app.db.database import SessionLocal
from app.db.models import AgentEvaluation, AgentFeedbackReport

logger = get_logger(__name__)

FEEDBACK_SYSTEM_PROMPT = """你是Agent优化专家。

根据以下Agent评测数据，进行系统化分析：

分析维度：
1. 常见错误模式 — 哪些类型的错误反复出现
2. Prompt优化建议 — system prompt 需要如何改进
3. Tool调用优化建议 — 工具选择和使用是否有问题
4. RAG优化建议 — 知识库检索是否充分

输出JSON格式：
```json
{
    "average_score": 8.5,
    "issues": [
        "风险提示不足",
        "知识库引用不足"
    ],
    "suggestions": [
        "在所有基金分析回答中强制包含风险提示段落",
        "提高risk_tool调用概率，确保每次分析都评估风险",
        "在prompt中明确要求引用数据来源"
    ]
}
```"""


def _call_deepseek_feedback(messages: list[dict]) -> tuple[str, dict]:
    """调用 DeepSeek 生成反馈分析。"""
    payload = {
        "model": settings.DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": 0.2,
    }
    try:
        response = requests.post(
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            proxies={"http": None, "https": None},
            timeout=(10.0, 60.0),
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"].get("content", "")
        usage = data.get("usage", {})
        logger.info("[feedback] usage: tokens=%s", usage.get("total_tokens", "?"))
        return content.strip(), usage
    except requests.RequestException as e:
        logger.error("[feedback] deepseek request failed: %s", e)
        raise


def _parse_feedback(raw: str) -> dict:
    """解析 DeepSeek 反馈分析结果。"""
    code_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', raw)
    if code_match:
        raw = code_match.group(1).strip()

    try:
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError(f"not dict: {type(result)}")

        return {
            "average_score": float(result.get("average_score", 5.0)),
            "issues": result.get("issues", []) if isinstance(result.get("issues"), list) else [],
            "suggestions": result.get("suggestions", []) if isinstance(result.get("suggestions"), list) else [],
        }
    except (json.JSONDecodeError, ValueError, TypeError) as e:
        logger.warning("[feedback] parse failed: %s", e)
        return {
            "average_score": 5.0,
            "issues": [f"解析异常: {e}"],
            "suggestions": [],
        }


def _query_evaluation_stats(
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    user_id: int | None = None,
) -> dict:
    """查询评测统计数据。

    Returns:
        {total, avg_overall, avg_safety, avg_accuracy, worst_cases: [...], summary}
    """
    db = SessionLocal()
    try:
        query = db.query(AgentEvaluation)
        if user_id is not None:
            query = query.filter(AgentEvaluation.user_id_fk == user_id)
        if start_time:
            query = query.filter(AgentEvaluation.created_at >= start_time)
        if end_time:
            query = query.filter(AgentEvaluation.created_at <= end_time)

        evaluations = query.order_by(AgentEvaluation.overall_score.asc()).all()

        if not evaluations:
            return {"total": 0, "avg_overall": 0, "avg_safety": 0, "avg_accuracy": 0,
                    "worst_cases": [], "summary": "暂无评测数据"}

        total = len(evaluations)
        avg_overall = sum(e.overall_score for e in evaluations) / total
        avg_safety = sum(e.safety_score for e in evaluations) / total
        avg_accuracy = sum(e.accuracy_score for e in evaluations) / total

        # 最低评分 Top 3
        worst = evaluations[:3]
        worst_cases = []
        for e in worst:
            fb = {}
            if e.feedback:
                try:
                    fb = json.loads(e.feedback)
                except (json.JSONDecodeError, TypeError):
                    pass
            worst_cases.append({
                "trace_id": e.trace_id_fk,
                "overall": e.overall_score,
                "safety": e.safety_score,
                "accuracy": e.accuracy_score,
                "feedback": fb,
            })

        # 按安全问题分类
        low_safety = [e for e in evaluations if e.safety_score <= 4]
        low_accuracy = [e for e in evaluations if e.accuracy_score <= 4]

        summary = f"共 {total} 条评测记录。"
        summary += f"平均综合评分: {avg_overall:.1f}/10。"
        summary += f"安全评分 < 5: {len(low_safety)} 条。"
        summary += f"准确性评分 < 5: {len(low_accuracy)} 条。"

        return {
            "total": total,
            "avg_overall": round(avg_overall, 1),
            "avg_safety": round(avg_safety, 1),
            "avg_accuracy": round(avg_accuracy, 1),
            "worst_cases": worst_cases,
            "summary": summary,
            "low_safety_count": len(low_safety),
            "low_accuracy_count": len(low_accuracy),
        }
    finally:
        db.close()


def generate_feedback_report(
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    user_id: int | None = None,
) -> dict | None:
    """生成周期性 Agent 反馈学习报告。

    流程：
    1. 查询评测统计数据
    2. 构建 Prompt 调用 DeepSeek 分析
    3. 保存报告到 agent_feedback_reports
    4. 返回报告摘要

    Args:
        start_time: 分析周期起始（默认 7 天前）
        end_time:   分析周期结束（默认现在）
        user_id:    用户范围（None = 全局）

    Returns:
        {report_id, period_start, period_end, total_requests, average_score,
         issues, suggestions}
        失败返回 None
    """
    if end_time is None:
        end_time = datetime.now()
    if start_time is None:
        start_time = end_time - timedelta(days=7)

    # 1. 统计
    stats = _query_evaluation_stats(start_time, end_time, user_id)
    if stats["total"] == 0:
        logger.warning("[feedback] no evaluation data in period")
        return None

    # 2. 构建 Prompt
    worst_text = json.dumps(stats["worst_cases"], ensure_ascii=False, indent=2)

    user_message = f"""## 评测数据统计

- 评测总数: {stats['total']}
- 平均综合评分: {stats['avg_overall']}/10
- 平均安全性评分: {stats['avg_safety']}/10
- 平均准确性评分: {stats['avg_accuracy']}/10
- 低安全评分 (<5): {stats['low_safety_count']} 条
- 低准确性评分 (<5): {stats['low_accuracy_count']} 条

## 最低评分案例

{worst_text}

请分析以上数据，给出常见问题和优化建议。"""

    messages = [
        {"role": "system", "content": FEEDBACK_SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ]

    logger.info("[feedback] generating report: period=%s → %s count=%d",
                start_time.isoformat(), end_time.isoformat(), stats["total"])

    # 3. 调用 DeepSeek
    try:
        raw, usage = _call_deepseek_feedback(messages)
        logger.info("[feedback] raw: %s", raw[:200])
        analysis = _parse_feedback(raw)
    except Exception as e:
        logger.error("[feedback] analysis failed: %s", e)
        # 降级：仅基于统计生成
        analysis = {
            "average_score": stats["avg_overall"],
            "issues": [],
            "suggestions": [],
        }

    # 4. 保存报告
    db = SessionLocal()
    try:
        report = AgentFeedbackReport(
            user_id_fk=user_id,
            period_start=start_time,
            period_end=end_time,
            total_requests=stats["total"],
            average_score=stats["avg_overall"],
            average_safety_score=stats["avg_safety"],
            average_accuracy_score=stats["avg_accuracy"],
            common_issues=json.dumps(analysis.get("issues", []), ensure_ascii=False),
            optimization_suggestions=json.dumps(analysis.get("suggestions", []), ensure_ascii=False),
        )
        db.add(report)
        db.commit()
        db.refresh(report)

        logger.info("[feedback] report saved: id=%d avg=%.1f issues=%d suggestions=%d",
                    report.id, stats["avg_overall"],
                    len(analysis.get("issues", [])),
                    len(analysis.get("suggestions", [])))

        return {
            "report_id": report.id,
            "period_start": report.period_start.isoformat(),
            "period_end": report.period_end.isoformat(),
            "total_requests": report.total_requests,
            "average_score": report.average_score,
            "average_safety_score": report.average_safety_score,
            "average_accuracy_score": report.average_accuracy_score,
            "issues": json.loads(report.common_issues) if report.common_issues else [],
            "suggestions": json.loads(report.optimization_suggestions) if report.optimization_suggestions else [],
        }
    except Exception as e:
        db.rollback()
        logger.error("[feedback] db save failed: %s", e)
        return None
    finally:
        db.close()


def get_latest_report(user_id: int | None = None) -> dict | None:
    """获取最近一次反馈报告。

    Args:
        user_id: None = 全局报告，int = 用户报告

    Returns:
        报告 dict，无报告返回 None
    """
    db = SessionLocal()
    try:
        query = db.query(AgentFeedbackReport).order_by(
            AgentFeedbackReport.created_at.desc()
        )
        if user_id is not None:
            query = query.filter(AgentFeedbackReport.user_id_fk == user_id)

        report = query.first()
        if not report:
            return None

        return {
            "report_id": report.id,
            "period_start": report.period_start.isoformat() if report.period_start else None,
            "period_end": report.period_end.isoformat() if report.period_end else None,
            "total_requests": report.total_requests,
            "average_score": report.average_score,
            "average_safety_score": report.average_safety_score,
            "average_accuracy_score": report.average_accuracy_score,
            "issues": json.loads(report.common_issues) if report.common_issues else [],
            "suggestions": json.loads(report.optimization_suggestions) if report.optimization_suggestions else [],
            "created_at": report.created_at.isoformat() if report.created_at else None,
        }
    finally:
        db.close()
