"""Benchmark Metrics：指标计算与报告生成。

Phase 10-22 v2:
    5 维度指标计算与结构化报告输出。
"""
from datetime import datetime

from app.db.database import SessionLocal
from app.db.models import BenchmarkCase, BenchmarkResult
from app.core.logger import get_logger

logger = get_logger(__name__)


class BenchmarkMetrics:
    """Benchmark 指标计算器 & 报告生成器。"""

    # ---- 单次运行汇总 ----
    @staticmethod
    def build_report(run_result: dict) -> dict:
        """从 runner 返回的原始结果构建结构化报告。

        Input:
            {summary, metrics, results}
        Output:
            {accuracy, avg_score, latency, token_cost,
             dimensions: {tool_accuracy, rag_recall, answer_quality, safety, token_efficiency},
             category_breakdown, summary, results}
        """
        metrics = run_result.get("metrics", {})
        results = run_result.get("results", [])
        summary = run_result.get("summary", {})

        # 按类别分维度统计
        category_breakdown = BenchmarkMetrics._category_breakdown(results)

        report = {
            "accuracy": metrics.get("accuracy", 0),
            "avg_score": metrics.get("avg_score", 0),
            "latency": {
                "avg_ms": metrics.get("avg_latency_ms", 0),
                "total_ms": metrics.get("total_latency_ms", 0),
            },
            "token_cost": {
                "avg": metrics.get("avg_token_cost", 0),
                "total": metrics.get("total_token_cost", 0),
            },
            "dimensions": {
                "tool_accuracy": metrics.get("tool_accuracy"),
                "rag_recall": metrics.get("rag_recall"),
                "answer_quality": metrics.get("answer_quality"),
                "safety": metrics.get("safety_score"),
                "token_efficiency": metrics.get("token_efficiency"),
            },
            "category_breakdown": category_breakdown,
            "summary": summary,
            "results": results,
            "generated_at": datetime.now().isoformat(),
        }
        return report

    @staticmethod
    def _category_breakdown(results: list[dict]) -> dict:
        """按类别分维度统计。"""
        from collections import defaultdict

        cat_stats = defaultdict(lambda: {
            "total": 0, "passed": 0,
            "tool_acc": [], "rag_recall": [], "quality": [],
            "safety": [], "efficiency": [], "latency": [], "tokens": [],
        })

        for r in results:
            cat = r.get("category", "unknown")
            cat_stats[cat]["total"] += 1
            if r.get("passed"):
                cat_stats[cat]["passed"] += 1
            if r.get("tool_accuracy") is not None:
                cat_stats[cat]["tool_acc"].append(r["tool_accuracy"])
            if r.get("rag_recall") is not None:
                cat_stats[cat]["rag_recall"].append(r["rag_recall"])
            cat_stats[cat]["quality"].append(r.get("answer_quality", 0))
            cat_stats[cat]["safety"].append(r.get("safety_score", 0))
            cat_stats[cat]["efficiency"].append(r.get("token_efficiency", 0))
            cat_stats[cat]["latency"].append(r.get("latency_ms", 0))
            if r.get("token_cost") is not None:
                cat_stats[cat]["tokens"].append(r["token_cost"])

        def _mean(vals):
            return round(sum(vals) / len(vals), 2) if vals else 0

        breakdown = {}
        for cat, stats in sorted(cat_stats.items()):
            total = stats["total"]
            breakdown[cat] = {
                "total": total,
                "passed": stats["passed"],
                "pass_rate": round(stats["passed"] / total * 100, 1) if total else 0,
                "avg_tool_accuracy": _mean(stats["tool_acc"]),
                "avg_rag_recall": _mean(stats["rag_recall"]),
                "avg_answer_quality": _mean(stats["quality"]),
                "avg_safety_score": _mean(stats["safety"]),
                "avg_token_efficiency": _mean(stats["efficiency"]),
                "avg_latency_ms": _mean(stats["latency"]),
                "avg_token_cost": _mean(stats["tokens"]),
            }
        return breakdown

    # ---- 历史对比 ----
    @staticmethod
    def get_history_trend(runs: int = 5) -> dict:
        """获取最近 N 次运行的趋势数据。"""
        db = SessionLocal()
        try:
            # 按 created_at 分组获取最新的 N 次运行
            # 每次运行通过 created_at 窗口区分
            results = (
                db.query(BenchmarkResult)
                .order_by(BenchmarkResult.created_at.desc())
                .limit(runs * 100)  # 足够多的行
                .all()
            )

            if not results:
                return {"runs": [], "trend": {}}

            # group by batch (datetime rounded to minute)
            from collections import defaultdict
            batches = defaultdict(list)
            for r in results:
                key = r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "unknown"
                if len(batches[key]) < 50:
                    batches[key].append(r)

            runs_list = []
            for batch_key in sorted(batches.keys())[-runs:]:
                batch_results = batches[batch_key]
                scores = [r.score for r in batch_results]
                passed = sum(1 for r in batch_results if r.passed)
                tool_accs = [r.tool_accuracy for r in batch_results if r.tool_accuracy is not None]
                rag_recs = [r.rag_recall for r in batch_results if r.rag_recall is not None]
                quals = [r.answer_quality for r in batch_results if r.answer_quality is not None]
                safes = [r.safety_score_v2 for r in batch_results if r.safety_score_v2 is not None]
                tokens = [r.token_cost for r in batch_results if r.token_cost is not None]

                def _m(vs):
                    return round(sum(vs) / len(vs), 2) if vs else 0

                runs_list.append({
                    "batch": batch_key,
                    "total": len(batch_results),
                    "passed": passed,
                    "accuracy": round(passed / len(batch_results), 2) if batch_results else 0,
                    "avg_score": _m(scores),
                    "avg_tool_accuracy": _m(tool_accs),
                    "avg_rag_recall": _m(rag_recs),
                    "avg_answer_quality": _m(quals),
                    "avg_safety_score": _m(safes),
                    "avg_token_cost": _m(tokens),
                })

            return {"runs": runs_list, "trend": BenchmarkMetrics._compute_trend(runs_list)}
        finally:
            db.close()

    @staticmethod
    def _compute_trend(runs: list[dict]) -> dict:
        """计算趋势（上升/下降/持平）。"""
        if len(runs) < 2:
            return {"direction": "insufficient_data"}

        def _dir(v1, v2):
            if v2 > v1 * 1.02:
                return "up"
            elif v2 < v1 * 0.98:
                return "down"
            return "stable"

        first, last = runs[0], runs[-1]
        return {
            "accuracy": _dir(first.get("accuracy", 0), last.get("accuracy", 0)),
            "avg_score": _dir(first.get("avg_score", 0), last.get("avg_score", 0)),
            "avg_tool_accuracy": _dir(first.get("avg_tool_accuracy", 0), last.get("avg_tool_accuracy", 0)),
            "avg_rag_recall": _dir(first.get("avg_rag_recall", 0), last.get("avg_rag_recall", 0)),
            "avg_answer_quality": _dir(first.get("avg_answer_quality", 0), last.get("avg_answer_quality", 0)),
            "avg_safety_score": _dir(first.get("avg_safety_score", 0), last.get("avg_safety_score", 0)),
            "avg_token_cost": _dir(first.get("avg_token_cost", 0), last.get("avg_token_cost", 0)),
        }

    # ---- 综合统计 ----
    @staticmethod
    def get_overall_stats() -> dict:
        """获取全局 BenchMark 统计。"""
        db = SessionLocal()
        try:
            total_cases = db.query(BenchmarkCase).count()
            total_results = db.query(BenchmarkResult).count()
            total_passed = db.query(BenchmarkResult).filter(
                BenchmarkResult.passed == True
            ).count()

            # 分类统计
            from collections import defaultdict
            cat_stats = defaultdict(lambda: {"total": 0, "passed": 0, "avg_score": []})
            cases = db.query(BenchmarkCase).all()
            for c in cases:
                cat_stats[c.category]["total"] += 1

            results = db.query(BenchmarkResult).all()
            for r in results:
                case = db.query(BenchmarkCase).filter(
                    BenchmarkCase.id == r.case_id
                ).first()
                cat = case.category if case else "unknown"
                cat_stats[cat]["avg_score"].append(r.score)
                if r.passed:
                    cat_stats[cat]["passed"] += 1

            category_stats = {}
            for cat, s in cat_stats.items():
                category_stats[cat] = {
                    "cases": s["total"],
                    "avg_score": round(sum(s["avg_score"]) / len(s["avg_score"]), 2) if s["avg_score"] else 0,
                    "pass_rate": round(s["passed"] / len(s["avg_score"]) * 100, 1) if s["avg_score"] else 0,
                }

            return {
                "total_cases": total_cases,
                "total_results": total_results,
                "total_passed": total_passed,
                "overall_pass_rate": round(total_passed / total_results * 100, 1) if total_results else 0,
                "category_stats": category_stats,
            }
        finally:
            db.close()
