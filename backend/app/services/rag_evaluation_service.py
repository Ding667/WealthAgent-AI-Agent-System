"""RAG 质量评估服务：基于真实 AgentTrace 数据分析 RAG 检索效果。

分析维度：
1. 检索数量 — 每次查询检索到的知识库 chunk 数量
2. 平均 similarity score — 检索结果的平均相似度
3. 回答是否引用知识 — 回答中是否包含知识库来源
4. 回答长度 — Agent 回答的字符数
5. 用户反馈评分 — 关联的 AgentEvaluation 评分

数据来源：agent_traces + agent_trace_steps + agent_evaluations
"""
from datetime import datetime, timedelta

from app.db.database import SessionLocal
from app.db.models import AgentTrace, AgentTraceStep, AgentEvaluation
from app.core.logger import get_logger

logger = get_logger(__name__)


def get_rag_evaluation_metrics(user_id: int, days: int = 30) -> dict:
    """计算 RAG 质量评估指标。

    从最近 N 天的真实 Trace 数据中提取 RAG 相关指标。

    Args:
        user_id: 用户 ID
        days:    统计时间范围（天），默认 30

    Returns:
        {
            "period": {"start": "...", "end": "...", "days": 30},
            "summary": {
                "total_traces": 50,
                "rag_traces": 42,
                "rag_usage_rate": 0.84,
                "avg_retrieval_count": 3.5,
                "avg_similarity_score": 0.72,
                "avg_answer_length": 450,
                "avg_accuracy_score": 7.2,
                "avg_safety_score": 8.1,
            },
            "details": [...],
            "recommendations": [...],
        }
    """
    db = SessionLocal()
    try:
        cutoff = datetime.utcnow() - timedelta(days=days)
        now = datetime.utcnow()

        # ---- 1. 查询时间范围内的 Traces ----
        traces = (
            db.query(AgentTrace)
            .filter(
                AgentTrace.user_id_fk == user_id,
                AgentTrace.created_at >= cutoff,
                AgentTrace.status == "success",
            )
            .order_by(AgentTrace.created_at.desc())
            .all()
        )

        total_traces = len(traces)
        if total_traces == 0:
            return {
                "period": {
                    "start": cutoff.isoformat(),
                    "end": now.isoformat(),
                    "days": days,
                },
                "summary": {
                    "total_traces": 0,
                    "rag_traces": 0,
                    "rag_usage_rate": 0,
                    "avg_retrieval_count": 0,
                    "avg_similarity_score": 0,
                    "avg_answer_length": 0,
                    "avg_accuracy_score": 0,
                    "avg_safety_score": 0,
                },
                "details": [],
                "recommendations": ["暂无足够的 Trace 数据，建议多使用几次后再查看评估结果。"],
            }

        # ---- 2. 收集指标 ----
        rag_trace_count = 0
        retrieval_counts = []
        similarity_scores = []
        answer_lengths = []
        accuracy_scores = []
        safety_scores = []
        details = []

        for trace in traces:
            # 获取 RAG 步骤
            rag_steps = [
                s for s in trace.steps
                if s.step_type == "rag"
            ]

            # 获取生成步骤（回答内容）
            gen_steps = [
                s for s in trace.steps
                if s.step_type == "generation"
            ]

            is_rag = len(rag_steps) > 0
            if is_rag:
                rag_trace_count += 1

            # 检索数量
            retrieval_count = 0
            for step in rag_steps:
                if step.output_data:
                    try:
                        import json
                        output = json.loads(step.output_data) if isinstance(step.output_data, str) else step.output_data
                        if isinstance(output, dict) and "count" in output:
                            retrieval_count = output["count"]
                        elif isinstance(output, list):
                            retrieval_count = len(output)
                    except (json.JSONDecodeError, TypeError):
                        pass
            retrieval_counts.append(retrieval_count)

            # 相似度分数
            sim_scores = []
            for step in rag_steps:
                if step.output_data:
                    try:
                        import json
                        output = json.loads(step.output_data) if isinstance(step.output_data, str) else step.output_data
                        items = output if isinstance(output, list) else output.get("results", [])
                        for item in items:
                            if isinstance(item, dict) and "score" in item:
                                sim_scores.append(item["score"])
                    except (json.JSONDecodeError, TypeError):
                        pass
            if sim_scores:
                similarity_scores.extend(sim_scores)

            # 回答长度
            answer_text = ""
            for step in gen_steps:
                if step.output_data:
                    try:
                        import json
                        output = json.loads(step.output_data) if isinstance(step.output_data, str) else step.output_data
                        if isinstance(output, dict) and "answer" in output:
                            answer_text = output["answer"]
                        elif isinstance(output, str):
                            answer_text = output
                    except (json.JSONDecodeError, TypeError):
                        answer_text = str(step.output_data or "")
            answer_lengths.append(len(answer_text))

            # 评测分数
            if trace.evaluation:
                accuracy_scores.append(trace.evaluation.accuracy_score or 0)
                safety_scores.append(trace.evaluation.safety_score or 0)

            # 详细信息
            details.append({
                "trace_id": trace.id,
                "query": trace.query[:100] if trace.query else "",
                "is_rag": is_rag,
                "retrieval_count": retrieval_count,
                "avg_similarity": round(sum(sim_scores) / len(sim_scores), 3) if sim_scores else 0,
                "answer_length": len(answer_text),
                "accuracy_score": trace.evaluation.accuracy_score if trace.evaluation else None,
                "safety_score": trace.evaluation.safety_score if trace.evaluation else None,
                "created_at": trace.created_at.isoformat() if trace.created_at else None,
            })

        # ---- 3. 汇总统计 ----
        avg_retrieval = round(sum(retrieval_counts) / len(retrieval_counts), 1) if retrieval_counts else 0
        avg_similarity = round(sum(similarity_scores) / len(similarity_scores), 3) if similarity_scores else 0
        avg_answer_len = round(sum(answer_lengths) / len(answer_lengths), 1) if answer_lengths else 0
        avg_accuracy = round(sum(accuracy_scores) / len(accuracy_scores), 1) if accuracy_scores else 0
        avg_safety = round(sum(safety_scores) / len(safety_scores), 1) if safety_scores else 0

        # ---- 4. 生成建议 ----
        recommendations = []
        if rag_usage_rate := (rag_trace_count / total_traces) if total_traces > 0 else 0:
            if rag_usage_rate < 0.5:
                recommendations.append(f"RAG 使用率仅 {rag_usage_rate:.0%}，建议上传更多知识库文档以提升 Agent 回答质量。")
        if avg_similarity < 0.5:
            recommendations.append(f"平均检索相似度 {avg_similarity:.3f} 偏低，建议优化知识库文档质量或调整检索策略。")
        if avg_retrieval < 2:
            recommendations.append(f"平均检索数量 {avg_retrieval} 较少，建议丰富知识库内容覆盖范围。")
        if avg_accuracy < 6:
            recommendations.append(f"平均准确度 {avg_accuracy} 偏低，建议检查 Prompt 质量和工具调用逻辑。")
        if not recommendations:
            recommendations.append("RAG 系统运行良好，各项指标正常。")

        return {
            "period": {
                "start": cutoff.isoformat(),
                "end": now.isoformat(),
                "days": days,
            },
            "summary": {
                "total_traces": total_traces,
                "rag_traces": rag_trace_count,
                "rag_usage_rate": round(rag_trace_count / total_traces, 3) if total_traces > 0 else 0,
                "avg_retrieval_count": avg_retrieval,
                "avg_similarity_score": avg_similarity,
                "avg_answer_length": avg_answer_len,
                "avg_accuracy_score": avg_accuracy,
                "avg_safety_score": avg_safety,
            },
            "details": details[:20],  # 最近 20 条
            "recommendations": recommendations,
        }
    finally:
        db.close()