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

    # 数据库迁移（非致命：失败时警告但不退出）
    echo "[entrypoint] running DB migration..."
    set +e
    python -c "
import sys, traceback
try:
    from app.db.database import engine
    from app.db.models import Base
    Base.metadata.create_all(bind=engine)
    print('[entrypoint] migration done')
except Exception as e:
    print(f'[entrypoint] migration WARNING: {e}', file=sys.stderr)
    # 打印简要 traceback 帮助排查
    print(traceback.format_exc(), file=sys.stderr)
    sys.exit(0)
"
    MIGRATE_EXIT=$?
    set -e

    if [ $MIGRATE_EXIT -ne 0 ]; then
        echo "[entrypoint] migration had issues but will start anyway (DB may need init)"
    fi

    echo "[entrypoint] starting uvicorn (workers=${APP_WORKERS})"
    exec uvicorn app.main:app \
        --host 0.0.0.0 \
        --port ${APP_PORT} \
        --workers ${APP_WORKERS} \
        --proxy-headers \
        --forwarded-allow-ips '*'
fi
