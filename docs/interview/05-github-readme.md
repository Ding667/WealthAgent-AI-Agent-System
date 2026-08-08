# WealthAgent — Enterprise AI Agent for Wealth Management

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green.svg)](https://fastapi.tiangolo.com/)
[![Vue](https://img.shields.io/badge/Vue-3.5-brightgreen.svg)](https://vuejs.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-blue.svg)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg)](https://www.docker.com/)
[![Tests](https://img.shields.io/badge/Tests-193%20passed-success.svg)]()
[![Lines](https://img.shields.io/badge/Code-15.8K%20lines-orange.svg)]()

> **Planning → Tool Calling → Reflection → Evaluation 闭环 | RAG 向量检索 | 全链路可观测 | Vue3 管理后台**

---

## 项目简介 | Overview

WealthAgent 是一个面向财富管理场景的企业级 AI Agent 应用平台。它不仅仅是一个 ChatBot，
而是实现了一整套 **AI Agent 生产级基础设施**：

- 🧠 **Agent 引擎**: Planning 规划 + Tool Calling 执行 + Reflection 反思 + Evaluation 评测
- 📚 **RAG Pipeline**: PDF/TXT/MD → 语义分块 → BGE 向量化 → PGVector 语义检索
- 🛡️ **安全防护**: Input/Output 双向过滤, 76 个攻击向量测试
- 📊 **可观测性**: AgentTrace 全链路追踪 + Vue3/ECharts 可视化 Dashboard
- 🔄 **反馈闭环**: 用户评分 → BadCase → Prompt 优化 → 灰度发布

---

## 架构 | Architecture

```
┌─────────────────────────────────────────────┐
│           Vue3 + Element Plus + ECharts      │
│   Dashboard · AgentTrace · Eval · Knowledge  │
└──────────────────┬──────────────────────────┘
                   │ HTTP / SSE
┌──────────────────┴──────────────────────────┐
│              FastAPI REST API (40+ endpoints) │
│   /chat  /stream  /traces  /knowledge  /admin │
└──────────────────┬──────────────────────────┘
                   │
┌──────────────────┴──────────────────────────┐
│              Agent Engine                     │
│  Planner → Tool Calling → Reflection → Eval  │
│  RAG Pipeline · Security Pipeline · Workflow │
└──────────────────┬──────────────────────────┘
                   │
┌──────────────────┴──────────────────────────┐
│   PostgreSQL (PGVector) · Redis · Celery     │
└─────────────────────────────────────────────┘
```

---

## 快速开始 | Quick Start

### 前置要求

- Docker & Docker Compose
- Node.js >= 18 (前端开发)
- Python 3.12 (后端开发)

### 一键启动

```bash
git clone https://github.com/yourname/WealthAgent.git
cd WealthAgent

# 启动所有服务 (PostgreSQL + Redis + FastAPI + Celery + Frontend)
docker compose up -d

# 初始化数据库
docker compose exec api python -m app.db.init_db

# 访问
# 前端: http://localhost:5173
# API:  http://localhost:8000
# 文档: http://localhost:8000/docs
```

### 手动启动 (开发模式)

```bash
# 后端
cd backend
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# 前端
cd frontend
npm install
npm run dev
```

---

## 项目结构 | Project Structure

```
WealthAgent/
├── backend/
│   ├── app/
│   │   ├── api/routes/          # 40+ API 端点
│   │   │   ├── chat.py          # Agent 对话 & SSE 流式
│   │   │   ├── knowledge.py     # 知识库管理
│   │   │   ├── benchmark.py     # Benchmark 评测
│   │   │   ├── workflow.py      # Workflow 编排
│   │   │   ├── admin.py         # 管理后台 API
│   │   │   └── ...
│   │   ├── services/            # 核心业务逻辑
│   │   │   ├── agent_service.py     # Agent 主循环
│   │   │   ├── planner_service.py   # 任务规划器
│   │   │   ├── reflection_service.py # 反思审核
│   │   │   ├── rag_service.py       # RAG 上下文构建
│   │   │   ├── knowledge_service.py # 知识库管理
│   │   │   ├── vector_service.py    # PGVector 操作
│   │   │   ├── embedding_service.py # 向量化
│   │   │   ├── evaluation_service.py# 自动评测
│   │   │   ├── security_service.py  # 安全过滤
│   │   │   ├── prompt_service.py    # Prompt 版本管理
│   │   │   ├── workflow_engine.py   # DAG 执行引擎
│   │   │   ├── benchmark_service.py # Benchmark 服务
│   │   │   └── tools/           # 工具插件
│   │   ├── db/models.py         # 20+ SQLAlchemy 模型
│   │   ├── schemas/             # Pydantic 数据模型
│   │   └── core/                # 配置 & 日志 & 中间件
│   ├── tests/                   # 193 测试用例
│   ├── migrations/              # SQL 迁移脚本
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── views/
│       │   ├── Dashboard.vue    # 仪表盘
│       │   ├── AgentTrace.vue   # 执行链路
│       │   ├── Evaluation.vue   # 评测分析
│       │   ├── Knowledge.vue    # 知识库管理
│       │   └── Feedback.vue     # 用户反馈
│       ├── components/Layout.vue
│       ├── api/admin.js         # API 封装
│       └── router/index.js
├── docker-compose.yml
└── README.md
```

---

## 核心特性 | Features

### 1. Agent 引擎 (Planning + Execution + Reflection)

| 阶段 | 功能 | 文件 |
|------|------|------|
| **Planning** | LLM 任务分解 → 生成 DAG 执行计划 | `planner_service.py` |
| **Execution** | 权限检查 → 工具调用 → 结果记录 | `agent_service.py` |
| **Reflection** | 数据一致性审核 → 幻觉检测 → 重试/补充 | `reflection_service.py` |
| **Evaluation** | 4 维度自动评分 (准确性/安全性/相关性/工具使用) | `evaluation_service.py` |

### 2. RAG 向量检索

```
Upload → Parse(PyPDF) → Split(500字) → Embed(BGE) → Store(PGVector) → Search(cos)
```

### 3. 自动化 Benchmark

50+ 金融场景测试用例，Celery 异步执行，覆盖：
- 基金查询 / 风险评估 / 收益计算 / 合规回答 / 幻觉检测 / 多轮对话

### 4. 安全防护

参考 OWASP LLM Top 10: InputFilter → OutputFilter → 76 个安全测试用例

### 5. 管理后台

Vue3 + Element Plus + ECharts: Dashboard / AgentTrace / Evaluation / Knowledge / Feedback

### 6. Prompt 版本管理

多版本存储 → 激活切换 → 场景隔离 → 灰度发布

---

## API 文档 | API Reference

启动后访问: http://localhost:8000/docs (Swagger UI)

| 模块 | 端点 | 说明 |
|------|------|------|
| Agent | `POST /api/chat` | Agent 对话 |
| Agent | `POST /api/chat/stream` | SSE 流式对话 |
| Knowledge | `POST /api/knowledge/upload` | 上传文档 |
| Knowledge | `GET /api/knowledge` | 知识库列表 |
| Knowledge | `DELETE /api/knowledge/{id}` | 删除文档 |
| Traces | `GET /api/traces` | 执行链路 |
| Benchmark | `POST /api/benchmark/run` | 运行 Benchmark |
| Workflow | `POST /api/workflow/execute` | 执行工作流 |
| Admin | `GET /api/admin/dashboard` | 仪表盘数据 |
| Admin | `GET /api/admin/traces` | 所有 Traces |
| Admin | `GET /api/admin/evaluations` | 所有评测 |

---

## 测试 | Tests

```bash
# 运行全部测试 (193 个)
cd backend && python -m pytest tests/ -v

# 分类运行
python tests/_test_knowledge_manager.py   # RAG 知识库 (53 tests)
python tests/_test_agent_security.py      # 安全测试 (76 tests)
python tests/_test_feedback_service.py    # 反馈服务 (50 tests)
python tests/_test_workflow_engine.py     # Workflow (14 tests)
```

---

## 技术栈 | Tech Stack

| 层级 | 技术 |
|------|------|
| **Frontend** | Vue 3.5, Element Plus 2.9, ECharts 5.5, Vue Router 4, Axios, Vite 6 |
| **Backend** | FastAPI 0.115, SQLAlchemy 2, Pydantic 2, Celery 5 |
| **AI** | DeepSeek-V3 (Chat), BGE-small-zh-v1.5 (Embedding) |
| **Database** | PostgreSQL 15 + PGVector |
| **Cache/Queue** | Redis 7 (Celery Broker) |
| **Deploy** | Docker, Docker Compose, Uvicorn, Nginx |

---

## License

MIT

---

## 作者 | Author

[Your Name] — AI Application Engineer

---

*Built with ❤️ for the AI Agent era.*
