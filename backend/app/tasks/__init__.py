"""Celery 异步任务定义。"""

from app.tasks.celery_app import celery_app
from app.core.logger import get_logger

logger = get_logger(__name__)


@celery_app.task(bind=True, name="ping")
def ping(self):
    """健康探测任务。"""
    logger.info("[celery] ping task executed")
    return "pong"


@celery_app.task(bind=True, name="echo", queue="high")
def echo(self, message: str):
    """回声任务（高优先级队列）。"""
    logger.info("[celery] echo: %s", message)
    return {"message": message, "reversed": message[::-1]}
