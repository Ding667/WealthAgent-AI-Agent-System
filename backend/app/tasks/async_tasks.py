"""Celery 异步 Agent 任务。

包含:
    async_agent_chat       — 异步 Agent 对话
    async_evaluate_trace   — 异步评测
    async_benchmark_run    — 异步 Benchmark
"""
import json
import uuid
import traceback
from datetime import datetime

from app.tasks.celery_app import celery_app
from app.core.logger import get_logger
from app.db.database import SessionLocal
from app.db.models import AsyncTask
from app.services.system_log_service import record_system_log

logger = get_logger(__name__)


# ============================================================
# Helper
# ============================================================

def _update_task_status(task_id: int, status: str, **kwargs):
    """更新 DB 中任务状态。"""
    db = SessionLocal()
    try:
        task = db.query(AsyncTask).filter(AsyncTask.id == task_id).first()
        if task:
            previous_status = task.status
            task.status = status
            task.updated_at = datetime.now()
            if "output_data" in kwargs:
                task.output_data = kwargs["output_data"]
            if "error" in kwargs:
                task.error = kwargs["error"]
            if "progress" in kwargs:
                task.progress = kwargs["progress"]
            if status in ("success", "failed"):
                task.completed_at = datetime.now()
                task.progress = 100 if status == "success" else task.progress
            if previous_status != status:
                event_code = {
                    "running": "task.started",
                    "success": "task.completed",
                    "failed": "task.failed",
                }.get(status)
                if event_code:
                    record_system_log(
                        category="task", event_code=event_code,
                        message={
                            "running": "异步任务开始",
                            "success": "异步任务完成",
                            "failed": "异步任务失败",
                        }[status],
                        status="success" if status == "success" else "failed" if status == "failed" else "started",
                        severity="error" if status == "failed" else "info",
                        detail={"task_type": task.task_type,
                                "from_status": previous_status,
                                "to_status": status,
                                "progress": task.progress,
                                "error_summary": str(task.error or "")[:300] if status == "failed" else None},
                        actor_user_id=task.user_id, subject_user_id=task.user_id,
                        resource_type="task", resource_id=task.id,
                        db=db, commit=False,
                    )
            db.commit()
    except Exception as e:
        logger.error("[celery] update_task_status failed: %s", e)
        db.rollback()
    finally:
        db.close()


# ============================================================
# async_agent_chat
# ============================================================

@celery_app.task(bind=True, name="async_agent_chat", queue="default",
                 max_retries=2, default_retry_delay=30)
def async_agent_chat(self, task_id: int, user_id: int, query: str,
                     session_id: int | None = None):
    """异步执行 Agent 对话。

    Args:
        task_id:    AsyncTask 主键 ID
        user_id:    用户 ID
        query:      用户问题
        session_id: 会话 ID（可选）
    """
    logger.info("[celery] async_agent_chat start: task=%d user=%d query_len=%d",
               task_id, user_id, len(query))

    _update_task_status(task_id, "running", progress=10)

    try:
        from app.services.agent_service import agent_loop_with_rag

        _update_task_status(task_id, "running", progress=30)

        request_id = str(getattr(self.request, "id", "") or "") or None
        result = agent_loop_with_rag(
            user_id=user_id, query=query, session_id=session_id,
            request_id=request_id,
        )

        _update_task_status(task_id, "running", progress=80)

        output = {
            "answer": result.get("answer", ""),
            "tool_calls": [
                {"name": tc["name"], "result": tc.get("result", {})}
                for tc in result.get("tool_calls", [])
            ],
            "usage": result.get("usage", {}),
        }

        _update_task_status(task_id, "success", output_data=output, progress=100)
        logger.info("[celery] async_agent_chat done: task=%d", task_id)
        return {"task_id": task_id, "status": "success"}

    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        tb = traceback.format_exc()
        logger.error("[celery] async_agent_chat failed: task=%d %s", task_id, err_msg)

        _update_task_status(task_id, "failed", error=err_msg, progress=0)

        # 重试
        try:
            raise self.retry(exc=e)
        except self.MaxRetriesExceededError:
            _update_task_status(task_id, "failed", error=f"max retries: {err_msg}")
            return {"task_id": task_id, "status": "failed", "error": err_msg}


# ============================================================
# async_evaluate_trace
# ============================================================

@celery_app.task(bind=True, name="async_evaluate_trace", queue="default",
                 max_retries=1, default_retry_delay=30)
def async_evaluate_trace(self, task_id: int, user_id: int, trace_id: int):
    """异步评估一条 Agent Trace。"""
    logger.info("[celery] async_evaluate start: task=%d trace=%d", task_id, trace_id)

    _update_task_status(task_id, "running", progress=10)

    try:
        from app.services.evaluation_service import evaluate_agent_trace

        _update_task_status(task_id, "running", progress=40)

        result = evaluate_agent_trace(trace_id=trace_id, user_id=user_id)

        _update_task_status(task_id, "success", output_data=result, progress=100)
        logger.info("[celery] async_evaluate done: task=%d", task_id)
        return {"task_id": task_id, "status": "success"}

    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        logger.error("[celery] async_evaluate failed: task=%d %s", task_id, err_msg)
        _update_task_status(task_id, "failed", error=err_msg)
        return {"task_id": task_id, "status": "failed", "error": err_msg}


# ============================================================
# async_benchmark_run
# ============================================================

@celery_app.task(bind=True, name="async_benchmark_run", queue="default",
                 max_retries=1, default_retry_delay=60)
def async_benchmark_run(self, task_id: int, user_id: int, case_ids: list[int] | None = None):
    """异步执行 Benchmark 评测。"""
    logger.info("[celery] async_benchmark start: task=%d cases=%s",
               task_id, case_ids)

    _update_task_status(task_id, "running", progress=5)

    try:
        from app.services.benchmark_service import run_benchmark

        _update_task_status(task_id, "running", progress=20)

        result = run_benchmark(user_id=user_id, case_ids=case_ids)

        output = {
            "total_cases": result.get("total", 0),
            "passed": result.get("passed", 0),
            "failed": result.get("failed", 0),
            "average_score": result.get("average_score", 0),
            "details": result.get("details", []),
        }

        _update_task_status(task_id, "success", output_data=output, progress=100)
        logger.info("[celery] async_benchmark done: task=%d", task_id)
        return {"task_id": task_id, "status": "success"}

    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        logger.error("[celery] async_benchmark failed: task=%d %s", task_id, err_msg)
        _update_task_status(task_id, "failed", error=err_msg)
        return {"task_id": task_id, "status": "failed", "error": err_msg}


# ============================================================
# Phase 10-27: async_process_document — 知识库文档异步处理
# ============================================================

@celery_app.task(bind=True, name="async_process_document", queue="default",
                 max_retries=2, default_retry_delay=60)
def async_process_document(self, knowledge_doc_id: int, async_task_id: int):
    """异步处理知识库文档：解析 → 分块 → 向量化 → 存储。

    由 knowledge API 在上传文件后分发。
    Worker 从 knowledge_documents.file_content 读取原始字节执行处理管线。

    Args:
        knowledge_doc_id: KnowledgeDocument 主键
        async_task_id:    AsyncTask 主键（用于进度追踪）
    """
    logger.info(
        "[celery] async_process_document start: kd_id=%d task_id=%d",
        knowledge_doc_id, async_task_id,
    )

    _update_task_status(async_task_id, "running", progress=5)

    try:
        from app.services.knowledge_service import process_document_async

        result = process_document_async(knowledge_doc_id, async_task_id)

        logger.info(
            "[celery] async_process_document done: kd_id=%d chunks=%d",
            knowledge_doc_id, result.get("chunk_count", 0),
        )
        return {
            "task_id": async_task_id,
            "status": "success",
            "result": result,
        }

    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        logger.error(
            "[celery] async_process_document failed: kd_id=%d %s",
            knowledge_doc_id, err_msg,
        )

        # 重试
        try:
            raise self.retry(exc=e)
        except self.MaxRetriesExceededError:
            _update_task_status(async_task_id, "failed",
                                error=f"max retries exceeded: {err_msg}")
            return {
                "task_id": async_task_id,
                "status": "failed",
                "error": err_msg,
            }
