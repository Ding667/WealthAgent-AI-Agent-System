"""Celery 应用配置。

启动 worker:
    celery -A app.tasks.celery_app worker --loglevel=info
"""
from celery import Celery
from app.core.config import settings

celery_app = Celery(
    "wealthagent",
    broker=settings.REDIS_URL if hasattr(settings, "REDIS_URL") else "redis://localhost:6379/0",
    backend=settings.REDIS_URL if hasattr(settings, "REDIS_URL") else "redis://localhost:6379/0",
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_queues={
        "default": {"exchange": "default", "routing_key": "default"},
        "high": {"exchange": "high", "routing_key": "high"},
    },
    task_default_queue="default",
    task_default_exchange="default",
    task_default_routing_key="default",
)

# 自动发现 tasks（显式列出以避免 __init__.py 循环导入导致缺失）
celery_app.autodiscover_tasks(["app.tasks", "app.tasks.async_tasks"])
