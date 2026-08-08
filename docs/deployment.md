# 部署文档

## 环境要求

### 必需

- **Docker** >= 24.0
- **Docker Compose** >= 2.20
- 至少 4GB 可用内存（首次启动需下载 Embedding 模型）

### 可选（本地开发）

- Python >= 3.10
- Node.js >= 18
- PostgreSQL 16 + pgvector

## Docker 一键部署（推荐）

```bash
# 1. 克隆项目
git clone https://github.com/Ding667/WealthAgent-AI-Agent-System.git
cd WealthAgent

# 2. 配置环境变量
copy .env.example .env
# 编辑 .env，填入你的 DeepSeek API Key
# DEEPSEEK_API_KEY=sk-your-actual-api-key
# JWT_SECRET_KEY=<random-64-char-string>

# 3. 启动全部服务
docker compose up -d --build
```

## 验证部署

```bash
# 查看服务状态（全部应为 healthy）
docker compose ps

# 预期输出:
# wealth_backend     healthy
# wealth_frontend    healthy
# wealth_nginx       healthy
# wealth_postgres    healthy
# wealth_redis       healthy
# wealth_worker      healthy
```

## 访问地址

| 服务 | 地址 |
|------|------|
| 前端 | http://localhost:5173 |
| 后端 API | http://localhost:8000 |
| Swagger 文档 | http://localhost:8000/docs |
| 健康检查 | http://localhost:8000/api/health |
| Prometheus | http://localhost:9090 (可选) |
| Grafana | http://localhost:3000 (可选) |

## 服务架构

```
                    ┌─────────────┐
                    │   Nginx:80  │ (反向代理 + 限流)
                    └──┬──────┬───┘
                       │      │
              ┌────────▼─┐  ┌─▼─────────┐
              │ Backend  │  │ Frontend  │
              │ :8000    │  │ :5173     │
              └─┬───┬────┘  └───────────┘
                │   │
        ┌───────▼─┐ ┌▼────────┐
        │Postgres │ │  Redis  │
        │ :5432   │ │  :6379  │
        └─────────┘ └──┬──────┘
                       │
                  ┌────▼──────┐
                  │  Worker   │ (Celery 异步)
                  └───────────┘
```

## 本地开发

### 后端

```bash
cd backend
copy .env.example .env  # 编辑填入本地配置
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### 前端

```bash
cd frontend
npm install
npm run dev
```

### 数据库

```bash
# 只启动数据库和 Redis
docker compose up -d postgres redis
```

## 配置说明

完整环境变量参考 `.env.example`：

```env
# ---- DeepSeek AI（必填）----
DEEPSEEK_API_KEY=sk-xxxxxxxx
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat

# ---- PostgreSQL ----
DB_USER=wealth
DB_PASSWORD=<strong-password>
DB_NAME=wealth_agent

# ---- JWT（必填）----
JWT_SECRET_KEY=<random-64-char-string>
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60
```

## 常见问题

### 1. Embedding 模型下载失败

**现象**: backend 日志显示 `model loading failed`

**解决**:
```bash
# 检查 HuggingFace 是否可达
docker exec wealth_backend curl -I https://huggingface.co

# 如需使用镜像（国内）
# 编辑 .env: HF_ENDPOINT=https://hf-mirror.com
```

### 2. 数据库连接失败

**现象**: `connection refused` 或 `PoolTimeout`

**解决**:
```bash
# 检查 PostgreSQL 是否 healthy
docker compose ps postgres

# 重启数据库
docker compose restart postgres
```

### 3. DeepSeek API Key 无效

**现象**: chat 返回 `401` 或 `AuthenticationError`

**解决**: 确保 `.env` 中 `DEEPSEEK_API_KEY` 正确，重启服务：
```bash
docker compose restart backend worker
```

### 4. Worker 不健康

**现象**: `celery inspect ping` 失败

**解决**:
```bash
# 查看 worker 日志
docker compose logs worker --tail=50

# 确保 Redis 可访问
docker compose ps redis
```

### 5. 端口冲突

**现象**: `port is already allocated`

**解决**:
```bash
# 修改 .env 中的端口配置
FRONTEND_PORT=5174
BACKEND_PORT=8001
NGINX_PORT=8080
```

## 停止与清理

```bash
# 停止所有服务
docker compose down

# 停止并删除数据（⚠️ 这将丢失所有数据）
docker compose down -v
```
