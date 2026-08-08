"""Agent Trace API：查询 Agent 执行历史与完整运行轨迹。"""
from fastapi import APIRouter, Depends, HTTPException

from app.db.models import User
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.schemas.response import ApiResponse
from app.services.trace_service import get_trace, get_user_traces
from app.services.evaluation_service import evaluate_agent_trace, get_evaluation
from app.services.rag_evaluation_service import get_rag_evaluation_metrics
from app.services.feedback_service import generate_feedback_report, get_latest_report
from app.services.optimization_service import generate_optimization_config

logger = get_logger(__name__)
router = APIRouter()


@router.get("/traces", response_model=ApiResponse)
def list_traces(
    limit: int = 20,
    offset: int = 0,
    status: str = "",
    mode: str = "",
    current_user: User = Depends(get_current_user),
):
    """查询当前用户的 Agent 执行记录（支持分页和筛选）。"""
    traces = get_user_traces(user_id=current_user.id, limit=limit)
    if traces is None:
        return ApiResponse(code=200, message="ok", data={"traces": [], "count": 0})

    # 前端兼容筛选（内存过滤，数据量小）
    if status:
        traces = [t for t in traces if t["status"] == status]
    if mode:
        traces = [t for t in traces if t["mode"] == mode]

    count = len(traces)
    # 分页
    traces = traces[offset:offset + limit]
    return ApiResponse(code=200, message="ok", data={"traces": traces, "count": count})


@router.get("/traces/{trace_id}")
def view_trace(
    trace_id: int,
    current_user: User = Depends(get_current_user),
):
    """查看一次完整的 Agent 执行过程（含所有步骤）。"""
    detail = get_trace(trace_id=trace_id, user_id=current_user.id)
    if detail is None:
        raise HTTPException(status_code=404, detail="追踪记录不存在或无权访问")
    return detail


@router.post("/traces/{trace_id}/evaluate")
def evaluate_trace(
    trace_id: int,
    current_user: User = Depends(get_current_user),
):
    """对一次 Agent 执行进行多维度质量评测。"""
    result = evaluate_agent_trace(trace_id=trace_id, user_id=current_user.id)
    if result is None:
        raise HTTPException(status_code=404, detail="追踪记录不存在或无权访问，或评测失败")
    # 移除 usage 细节，API 层不暴露
    return {
        "trace_id": result["trace_id"],
        "eval_id": result["eval_id"],
        "scores": result["scores"],
        "feedback": result["feedback"],
    }


@router.get("/traces/{trace_id}/evaluation")
def view_evaluation(
    trace_id: int,
    current_user: User = Depends(get_current_user),
):
    """查询一次 Agent 执行的评测结果。"""
    result = get_evaluation(trace_id=trace_id, user_id=current_user.id)
    if result is None:
        raise HTTPException(status_code=404, detail="评测结果不存在或无权访问")
    return result


@router.get("/evaluation/report/latest")
@router.get("/evaluation/report")
def view_report(
    current_user: User = Depends(get_current_user),
):
    """获取最近一次 Agent 反馈分析报告。"""
    report = get_latest_report(user_id=current_user.id)
    if report is None:
        raise HTTPException(status_code=404, detail="暂无反馈报告，请先 POST /evaluation/report/generate 生成")
    return report


@router.post("/evaluation/report/generate")
def create_report(
    current_user: User = Depends(get_current_user),
):
    """基于历史评测数据生成新的反馈分析报告。"""
    result = generate_feedback_report(user_id=current_user.id)
    if result is None:
        raise HTTPException(status_code=400, detail="当前周期内无评测数据，请先执行 Agent 任务并评测")
    return {"message": "报告生成成功", "report": result}


@router.get("/evaluation/rag")
def view_rag_evaluation(
    days: int = 30,
    current_user: User = Depends(get_current_user),
):
    """获取 RAG 质量评估指标（基于真实 Trace 数据）。

    示例: GET /api/evaluation/rag?days=30

    返回:
        {
            "period": {...},
            "summary": {
                "total_traces": 50,
                "rag_traces": 42,
                "rag_usage_rate": 0.84,
                "avg_retrieval_count": 3.5,
                "avg_similarity_score": 0.72,
                ...
            },
            "details": [...],
            "recommendations": [...],
        }
    """
    metrics = get_rag_evaluation_metrics(user_id=current_user.id, days=days)
    return metrics


@router.get("/evaluation/optimization")
def view_optimization(
    current_user: User = Depends(get_current_user),
):
    """获取当前活跃的 Agent 优化配置。"""
    config = generate_optimization_config()
    if config is None:
        raise HTTPException(status_code=404, detail="暂无优化配置，请先生成反馈报告")
    return config
