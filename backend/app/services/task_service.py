"""Async Task 服务：提交/查询/轮询异步任务。

在无 Celery worker 环境下降级为同步执行。
"""
import time

from app.db.database import SessionLocal
from app.db.models import AsyncTask
from app.core.logger import get_logger

logger = get_logger(__name__)

# Celery lazy import（避免循环导入）
_celery_available = None


def _check_celery() -> bool:
    """检测 Celery 是否可用（Redis 连通）。"""
    global _celery_available
    if _celery_available is not None:
        return _celery_available
    try:
        from app.tasks.celery_app import celery_app
        celery_app.control.ping(timeout=0.5)
        _celery_available = True
    except Exception:
        logger.warning("[async_task] Celery unavailable, falling back to sync")
        _celery_available = False
    return _celery_available


def submit_task(user_id: int, task_type: str, input_data: dict | None = None) -> dict | None:
    """提交异步任务。

    Args:
        user_id:   用户 ID
        task_type: 任务类型 (chat / evaluate / benchmark)
        input_data: 任务入参

    Returns:
        {id, status, task_type, created_at} 或 None
    """
    if task_type not in ("chat", "evaluate", "benchmark"):
        logger.warning("[async_task] invalid task_type: %s", task_type)
        return None

    db = SessionLocal()
    try:
        task = AsyncTask(
            user_id=user_id,
            task_type=task_type,
            status="pending",
            input_data=input_data or {},
            progress=0,
        )
        db.add(task)
        db.commit()
        db.refresh(task)

        task_dict = _to_dict(task)
        logger.info("[async_task] submitted: id=%d type=%s user=%d", task.id, task_type, user_id)

        # 提交到 Celery
        if _check_celery():
            from app.tasks.async_tasks import (
                async_agent_chat,
                async_evaluate_trace,
                async_benchmark_run,
            )
            if task_type == "chat":
                query = (input_data or {}).get("query", "")
                result = async_agent_chat.delay(task.id, user_id, query)
            elif task_type == "evaluate":
                trace_id = (input_data or {}).get("trace_id", 0)
                result = async_evaluate_trace.delay(task.id, user_id, trace_id)
            else:  # benchmark
                case_ids = (input_data or {}).get("case_ids")
                result = async_benchmark_run.delay(task.id, user_id, case_ids)

            task.celery_task_id = result.id
            db.commit()
            task_dict["celery_task_id"] = result.id

        return task_dict
    except Exception as e:
        logger.error("[async_task] submit failed: %s", e)
        db.rollback()
        return None
    finally:
        db.close()


def get_task(task_id: int, user_id: int | None = None) -> dict | None:
    """查询任务状态。

    Args:
        task_id: 任务 ID
        user_id: 用户 ID（可选，用于隔离）

    Returns:
        {id, status, task_type, progress, output_data, error, ...} 或 None
    """
    db = SessionLocal()
    try:
        q = db.query(AsyncTask).filter(AsyncTask.id == task_id)
        if user_id is not None:
            q = q.filter(AsyncTask.user_id == user_id)
        task = q.first()
        return _to_dict(task) if task else None
    finally:
        db.close()


def list_user_tasks(user_id: int, status: str | None = None, limit: int = 20) -> list[dict]:
    """列出用户的任务。

    Args:
        user_id: 用户 ID
        status:  筛选状态（可选）
        limit:   返回数量

    Returns:
        任务列表
    """
    db = SessionLocal()
    try:
        q = db.query(AsyncTask).filter(AsyncTask.user_id == user_id)
        if status:
            q = q.filter(AsyncTask.status == status)
        q = q.order_by(AsyncTask.created_at.desc()).limit(limit)
        return [_to_dict(t) for t in q.all()]
    finally:
        db.close()


def poll_until_done(task_id: int, user_id: int | None = None,
                    timeout: float = 120, interval: float = 1.0) -> dict | None:
    """轮询等待任务完成（同步阻塞）。

    Args:
        task_id:  任务 ID
        user_id:  用户 ID
        timeout:  超时秒数
        interval: 轮询间隔秒数

    Returns:
        完成的 task dict，超时返回 None
    """
    started = time.time()
    while time.time() - started < timeout:
        t = get_task(task_id, user_id=user_id)
        if t is None:
            return None
        if t["status"] in ("success", "failed"):
            return t
        time.sleep(interval)
    logger.warning("[async_task] poll timeout: task=%d", task_id)
    return None


def cancel_task(task_id: int, user_id: int) -> bool:
    """取消任务。"""
    db = SessionLocal()
    try:
        task = db.query(AsyncTask).filter(
            AsyncTask.id == task_id,
            AsyncTask.user_id == user_id,
        ).first()
        if not task:
            return False
        if task.status not in ("pending", "running"):
            return False

        # 撤销 Celery 任务
        if task.celery_task_id and _check_celery():
            try:
                from app.tasks.celery_app import celery_app
                celery_app.control.revoke(task.celery_task_id, terminate=True)
            except Exception:
                pass

        task.status = "failed"
        task.error = "cancelled by user"
        task.completed_at = None  # will be set by update
        from datetime import datetime
        task.completed_at = datetime.now()
        db.commit()
        logger.info("[async_task] cancelled: id=%d", task_id)
        return True
    except Exception as e:
        logger.error("[async_task] cancel failed: %s", e)
        db.rollback()
        return False
    finally:
        db.close()


def _to_dict(task: AsyncTask) -> dict:
    """ORM → dict。"""
    return {
        "id": task.id,
        "user_id": task.user_id,
        "task_type": task.task_type,
        "status": task.status,
        "input_data": task.input_data,
        "output_data": task.output_data,
        "error": task.error,
        "progress": task.progress,
        "celery_task_id": task.celery_task_id,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }
