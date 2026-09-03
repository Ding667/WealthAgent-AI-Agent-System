#!/usr/bin/env bash
# ============================================================
# WealthAgent Entrypoint
# - 等待 DB + Redis 就绪
# - 按 SERVICE 环境变量决定启动 backend / worker
# ============================================================
set -e

# 让 set -e 不影响函数内部的 subshell
handle_error() {
    echo "[entrypoint] WARNING: a non-critical step failed, continuing..."
}

APP_PORT=${APP_PORT:-8000}
APP_WORKERS=${APP_WORKERS:-1}

echo "=== WealthAgent starting (service=${SERVICE:-backend}) ==="

# ---- 等待 PostgreSQL ----
echo "[entrypoint] waiting for postgres..."
if ! scripts/wait-for-it.sh "${DB_HOST:-postgres}:${DB_PORT:-5432}" -t 60 -- echo "[entrypoint] postgres ready"; then
    echo "[entrypoint] ERROR: PostgreSQL not available after 60s"
    exit 1
fi

# ---- 等待 Redis ----
echo "[entrypoint] waiting for redis..."
if ! scripts/wait-for-it.sh "${REDIS_HOST:-redis}:${REDIS_PORT:-6379}" -t 30 -- echo "[entrypoint] redis ready"; then
    echo "[entrypoint] ERROR: Redis not available after 30s"
    exit 1
fi

cd /app

if [ "${SERVICE}" = "worker" ]; then
    # ---- Celery Worker ----
    echo "[entrypoint] starting celery worker"
    exec celery -A app.tasks.celery_app worker \
        --loglevel=info \
        --concurrency=${CELERY_CONCURRENCY:-4} \
        -Q ${CELERY_QUEUES:-default,high}
else
    # ---- FastAPI Backend ----

    # 数据库迁移（单一建表入口：pgvector 扩展 + ORM create_all + 增量 migration）
    # 幂等，可重复执行；失败时告警但保留原有「优雅降级」语义（不阻断启动）
    echo "[entrypoint] running DB migration (scripts/migrate.py)..."
    set +e
    python scripts/migrate.py
    MIGRATE_EXIT=$?
    set -e

    if [ $MIGRATE_EXIT -ne 0 ]; then
        echo "[entrypoint] migration failed (exit=$MIGRATE_EXIT) but will start anyway; check logs"
    fi

    echo "[entrypoint] starting uvicorn (workers=${APP_WORKERS})"
    exec uvicorn app.main:app \
        --host 0.0.0.0 \
        --port ${APP_PORT} \
        --workers ${APP_WORKERS} \
        --proxy-headers \
        --forwarded-allow-ips '*'
fi
