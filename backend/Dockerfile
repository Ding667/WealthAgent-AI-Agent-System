# ============================================================
# WealthAgent 生产镜像
# 阶段1: 依赖安装
# 阶段2: 运行
# ============================================================
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 系统依赖（psycopg 需 libpq-dev）
RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends \
        libpq-dev \
        gcc \
        curl \
    && rm -rf /var/lib/apt/lists/*

# pip 依赖 → 分层缓存
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ============================================================
# 运行阶段
# ============================================================
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends \
        libpq-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

COPY . .

RUN chmod +x scripts/entrypoint.sh scripts/wait-for-it.sh

EXPOSE 8000

ENTRYPOINT ["scripts/entrypoint.sh"]
