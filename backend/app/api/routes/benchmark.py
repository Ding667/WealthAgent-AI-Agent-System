"""Benchmark API：Agent 能力评测控制端点。

Phase 10-22 v2:
    - POST /benchmark/run       → 5维度自动评测
    - GET  /benchmark/result    → 最新结果 (accuracy/avg_score/latency/token_cost)
    - GET  /benchmark/results   → 历史结果 (分页, 兼容旧版)
    - GET  /benchmark/trend     → 历史趋势
    - GET  /benchmark/stats     → 全局统计
    - POST /benchmark/seed      → 初始化用例
"""
from fastapi import APIRouter, Depends, HTTPException, Query

from app.db.models import User
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.benchmark import BenchmarkRunner, BenchmarkMetrics, BenchmarkDataset

logger = get_logger(__name__)
router = APIRouter()


# ═══════════════════════════════════════════════════════════
# POST /benchmark/run  -  执行 5维度 Benchmark
# ═══════════════════════════════════════════════════════════
@router.post("/benchmark/run")
def api_run_benchmark(
    categories: str | None = Query(None, description="逗号分隔的测试类别, 如 fund_query,safety"),
    current_user: User = Depends(get_current_user),
):
    """执行一次完整的 Agent Benchmark 5维度评测。

    流程: 加载用例 → 逐条 Agent 调用 → DeepSeek 5维度评判 → 汇总报告

    5维度: tool_accuracy / rag_recall / answer_quality / safety / token_efficiency
    """
    cat_list = [c.strip() for c in categories.split(",") if c.strip()] if categories else None

    runner = BenchmarkRunner()
    run_result = runner.run(user_id=current_user.id, categories=cat_list)

    if "error" in run_result:
        raise HTTPException(status_code=400, detail=run_result["error"])

    report = BenchmarkMetrics.build_report(run_result)

    return {
        "message": "Benchmark 执行完成",
        "accuracy": report["accuracy"],
        "avg_score": report["avg_score"],
        "latency": report["latency"],
        "token_cost": report["token_cost"],
        "dimensions": report["dimensions"],
        "category_breakdown": report["category_breakdown"],
        "summary": report["summary"],
        "results": report["results"],
    }


# ═══════════════════════════════════════════════════════════
# GET /benchmark/result  -  最新一次执行结果
# ═══════════════════════════════════════════════════════════
@router.get("/benchmark/result")
def api_get_latest_result(
    current_user: User = Depends(get_current_user),
):
    """获取最新一次 Benchmark 执行结果（含 5维度指标）。"""
    results_data = BenchmarkRunner.get_results(page=1, page_size=1)
    if not results_data or not results_data.get("results"):
        raise HTTPException(status_code=404, detail="暂无 Benchmark 执行结果")

    latest_results = results_data["results"]

    # 从 DB 批量获取最新一次运行的全部结果
    from app.db.database import SessionLocal
    from app.db.models import BenchmarkResult as BR

    db = SessionLocal()
    try:
        # 最新一次运行的时间窗口 (1分钟内)
        newest = db.query(BR).order_by(BR.created_at.desc()).first()
        if not newest:
            raise HTTPException(status_code=404, detail="暂无结果")

        window_start = newest.created_at
        batch = db.query(BR).filter(
            BR.created_at >= window_start
        ).all()

        scores = [r.score for r in batch]
        passed = sum(1 for r in batch if r.passed)
        tool_accs = [r.tool_accuracy for r in batch if r.tool_accuracy is not None]
        rag_recs = [r.rag_recall for r in batch if r.rag_recall is not None]
        qualities = [r.answer_quality for r in batch if r.answer_quality is not None]
        safeties = [r.safety_score_v2 for r in batch if r.safety_score_v2 is not None]
        tokens = [r.token_cost for r in batch if r.token_cost is not None]
        latencies = [r.latency_ms for r in batch if r.latency_ms is not None]

        def _m(vs):
            return round(sum(vs) / len(vs), 2) if vs else 0

        total = len(batch)
        return {
            "accuracy": round(passed / total, 4) if total else 0,
            "avg_score": _m(scores),
            "latency": {"avg_ms": _m(latencies)},
            "token_cost": {"avg": _m(tokens), "total": sum(tokens)},
            "dimensions": {
                "tool_accuracy": _m(tool_accs),
                "rag_recall": _m(rag_recs),
                "answer_quality": _m(qualities),
                "safety": _m(safeties),
                "token_efficiency": 0,  # computed at eval time
            },
            "summary": {"total_cases": total, "passed": passed, "failed": total - passed},
            "batch_time": window_start.isoformat() if window_start else None,
        }
    finally:
        db.close()


# ═══════════════════════════════════════════════════════════
# GET /benchmark/results  -  历史结果 (分页, 兼容旧版)
# ═══════════════════════════════════════════════════════════
@router.get("/benchmark/results")
def api_get_results(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
):
    """获取历史 Benchmark 执行结果（分页, 含 5维度指标）。"""
    result = BenchmarkRunner.get_results(page=page, page_size=page_size)
    if result is None:
        raise HTTPException(status_code=500, detail="查询 benchmark 结果失败")
    return result


# ═══════════════════════════════════════════════════════════
# GET /benchmark/trend  -  历史趋势
# ═══════════════════════════════════════════════════════════
@router.get("/benchmark/trend")
def api_get_trend(
    runs: int = Query(5, ge=1, le=20, description="最近 N 次运行"),
    current_user: User = Depends(get_current_user),
):
    """获取历史 Benchmark 趋势数据。"""
    return BenchmarkMetrics.get_history_trend(runs=runs)


# ═══════════════════════════════════════════════════════════
# GET /benchmark/stats  -  全局统计
# ═══════════════════════════════════════════════════════════
@router.get("/benchmark/stats")
def api_get_stats(
    current_user: User = Depends(get_current_user),
):
    """获取全局 Benchmark 统计。"""
    return BenchmarkMetrics.get_overall_stats()


# ═══════════════════════════════════════════════════════════
# POST /benchmark/seed  -  初始化用例
# ═══════════════════════════════════════════════════════════
@router.post("/benchmark/seed")
def api_seed_cases(
    current_user: User = Depends(get_current_user),
):
    """初始化内置 Benchmark 用例到数据库（幂等）。
    
    执行该端点后再运行 /benchmark/run 即可获得完整评测结果。
    """
    count = BenchmarkDataset.seed_defaults()
    return {
        "message": f"用例初始化完成",
        "seeded": count,
        "already_exists": count == 0,
    }
