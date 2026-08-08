"""Async Task API：异步任务提交与查询。"""

from fastapi import APIRouter, Depends, HTTPException

from app.db.models import User
from app.core.security import get_current_user
from app.core.logger import get_logger
from app.services.task_service import (
    submit_task,
    get_task,
    list_user_tasks,
    poll_until_done,
    cancel_task,
)

logger = get_logger(__name__)
router = APIRouter()


@router.post("/tasks", status_code=201)
def api_submit_task(
    payload: dict,
    current_user: User = Depends(get_current_user),
):
    """提交异步任务。

    Body:
        {task_type: "chat"|"evaluate"|"benchmark", input_data: {...}}

    chat input_data:    {query}
    evaluate input_data: {trace_id}
    benchmark input_data:{case_ids?}
    """
    task_type = payload.get("task_type", "").strip()
    input_data = payload.get("input_data", {})

    if task_type not in ("chat", "evaluate", "benchmark"):
        raise HTTPException(status_code=400, detail="task_type must be chat/evaluate/benchmark")

    if not isinstance(input_data, dict):
        raise HTTPException(status_code=400, detail="input_data must be dict")

    if task_type == "chat" and not input_data.get("query"):
        raise HTTPException(status_code=400, detail="chat requires input_data.query")

    result = submit_task(
        user_id=current_user.id,
        task_type=task_type,
        input_data=input_data,
    )
    if result is None:
        raise HTTPException(status_code=500, detail="任务提交失败")

    return {"message": "任务已提交", "task": result}


@router.get("/tasks")
def api_list_tasks(
    status: str | None = None,
    current_user: User = Depends(get_current_user),
):
    """列出当前用户的异步任务。"""
    tasks = list_user_tasks(user_id=current_user.id, status=status)
    return {"tasks": tasks, "total": len(tasks)}


@router.get("/tasks/{task_id}")
def api_get_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
):
    """查询任务状态。"""
    result = get_task(task_id, user_id=current_user.id)
    if result is None:
        raise HTTPException(status_code=404, detail="任务不存在或无权访问")
    return result


@router.get("/tasks/{task_id}/result")
def api_poll_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
):
    """轮询等待任务结果（阻塞，最长 120s）。"""
    result = poll_until_done(
        task_id=task_id,
        user_id=current_user.id,
        timeout=120,
        interval=1.0,
    )
    if result is None:
        raise HTTPException(status_code=408, detail="任务超时或不存在")
    return result


@router.post("/tasks/{task_id}/cancel")
def api_cancel_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
):
    """取消任务。"""
    ok = cancel_task(task_id=task_id, user_id=current_user.id)
    if not ok:
        raise HTTPException(status_code=400, detail="取消失败（任务不存在或已完成）")
    return {"message": "任务已取消", "task_id": task_id}
