# WealthAgent

基于 RAG + Agent + Tool Calling 的智能财富管理助手系统。

## 核心技术

| 技术 | 说明 |
|------|------|
| Agent Architecture | 自研 Agent 引擎，Direct / Planning / Reflection 三种执行模式 |
| RAG Knowledge Base | PostgreSQL + pgvector 向量检索 + MMR 多样性重排 |
| Tool Calling | 6 个金融工具，基于 DeepSeek Function Calling |
| FastAPI Backend | Python 异步后端，SQLAlchemy ORM，Celery 任务队列 |
| Vue3 Frontend | Element Plus UI，SSE 流式对话，ECharts 可视化 |
| Docker Deployment | 8 服务编排，Nginx 反向代理，Prometheus 监控 |

## 核心功能

- **智能对话**：SSE 流式输出，Agent 自主决策工具调用，RAG 知识来源标注
- **Agent 执行追踪**：完整记录每一步决策（类型、工具、输入输出、耗时、状态）
- **知识库管理**：PDF / Markdown / TXT 上传，异步解析分块向量化
- **金融工具调用**：基金查询、风险分析、资产配置、收益计算
- **自动评测**：四维评分（准确性、相关性、安全性、工具使用合理性）

## Architecture

```mermaid
flowchart TD
    A[用户输入] --> B[Agent Planner]
    B --> C{任务判断}
    C -->|知识类| D[RAG Search]
    C -->|计算类| E[Tool Calling]
    D --> F[LLM Reasoning]
    E --> F
    F --> G[Response]
    G --> H[Trace 记录]
    G --> I[Evaluation 评测]
```

### 为什么这是 Agent 而不是 Chatbot

| 维度 | 普通 Chatbot | WealthAgent |
|------|-------------|-------------|
| 决策方式 | 单轮问答 | LLM 自主判断调用哪些工具 |
| 知识来源 | 仅模型参数 | RAG 知识库 + 工具实时数据 |
| 执行过程 | 不可见 | 完整 Trace 链路追踪 |
| 纠错能力 | 无 | Reflection 模式自我审查 |
| 评测体系 | 无 | 四维自动评测 + 人工反馈 |

## System Screenshots

### Chat Interface

支持 Agent 智能问答，展示工具调用过程和知识来源标注。

<img src="docs/images/chat.png" width="850">

### Agent Trace

完整记录 Agent 执行链路：步骤类型、工具名称、输入输出、耗时。

<img src="docs/images/agent_trace.png" width="850">

### Knowledge Base

文档上传、异步解析、分块 Embedding、向量存储、状态追踪。

<img src="docs/images/knowledge.png" width="850">

### Dashboard

系统概览：对话统计、Agent 调用分布、评测趋势。

<img src="docs/images/dashboard.png" width="850">

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue3 + Vite + Element Plus + ECharts |
| 后端 | Python FastAPI + SQLAlchemy + Celery |
| 数据库 | PostgreSQL 16 + pgvector |
| 向量模型 | BAAI/bge-small-zh-v1.5（512 维） |
| LLM | DeepSeek Chat API（Function Calling） |
| 部署 | Docker Compose + Nginx |
| 监控 | Prometheus + Grafana |

## 项目结构

```
WealthAgent/
├── frontend/                # Vue3 前端（6 个页面）
├── backend/                 # FastAPI 后端
│   ├── app/
│   │   ├── api/routes/      # 18 个 API 路由模块
│   │   ├── services/        # Agent / RAG / 工具 / Prompt 服务
│   │   ├── core/            # 配置 / 安全 / 日志
│   │   ├── db/              # 28 张数据表（ORM 模型）
│   │   └── tasks/           # Celery 异步任务
│   └── tests/               # 29 个测试脚本
├── knowledge_base/          # 内置知识库（32 篇金融文档）
├── db/                      # 数据库初始化 & 迁移脚本
├── nginx/                   # Nginx 反向代理配置
├── docs/                    # 架构 / RAG / 部署文档
├── docker-compose.yml       # 8 服务编排
└── .env.example             # 环境变量模板
```

## 核心功能

### Agent 智能对话
- SSE 流式输出，Markdown 渲染
- Agent 自主决策：用户问题 → LLM 判断 → 工具选择 → 工具执行 → 结果整合
- RAG 知识库检索 + 来源标注

### 6 个金融工具

| 工具 | 功能 | 数据来源 |
|------|------|----------|
| `knowledge_search` | 知识库专业检索 | 向量检索 |
| `get_fund_info` | 基金基本信息查询 | 模拟数据 |
| `analyze_risk` | 基金风险指标分析 | 模拟数据 |
| `risk_analysis` | 个人风险承受评测 | 算法模型 |
| `portfolio_analysis` | 资产配置分析 | 算法模型 |
| `calculate_return` | 复利收益计算 | 数学公式 |

> 所有工具返回均包含 `source: "simulation"` 和 `disclaimer`，明确标注模拟数据。

### 知识库管理
- 支持 PDF / Markdown / TXT 上传
- Celery 异步管线：解析 → 分块 → Embedding → 向量存储
- 文档状态实时轮询

### Agent 执行追踪
- 完整执行链路记录：步骤类型、工具名称、输入输出、耗时、状态

### 自动评测
- 四维评分：准确性、相关性、安全性、工具使用合理性

## 快速启动

### Docker Compose（推荐）

```bash
git clone https://github.com/Ding667/WealthAgent-AI-Agent-System.git
cd WealthAgent-AI-Agent-System

# 配置环境变量
cp .env.example .env
# 编辑 .env，填入 DeepSeek API Key

# 启动全部服务
docker compose up -d --build

# 查看服务状态
docker compose ps
```

**访问地址：**

| 服务 | 地址 |
|------|------|
| 前端 | http://localhost:5173 |
| Swagger 文档 | http://localhost:8000/docs |
| 健康检查 | http://localhost:8000/api/health |
| Nginx 代理 | http://localhost |

### 本地开发

```bash
# 后端（Python 3.10+）
cd backend
cp .env.example .env
pip install -r requirements.txt
uvicorn app.main:app --reload

# 前端（Node 18+）
cd frontend
npm install
npm run dev

# 只启动数据库
docker compose up -d postgres redis
```

## Development

```bash
# 运行测试
cd backend/tests
python _test_agent_chat.py    # Agent 对话测试
python _test_rag_chat.py      # RAG 检索测试
python _test_agent_trace.py   # Trace 追踪测试

# 数据库迁移
cd scripts
python _run_migrate.py
```

## Agent 执行流程

```
用户: "我25岁，风险偏好稳健，怎么配置资产？"
              │
              ▼
  ┌─────────────────────────┐
  │  Agent System Prompt     │
  │  分析需求 → 选择工具     │
  └───────────┬─────────────┘
              │
              ▼
  ┌─────────────────────────┐
  │  LLM Function Call       │
  │  → risk_analysis         │
  │  params: {age:25,        │
  │    preference:"稳健"}    │
  └───────────┬─────────────┘
              │
              ▼
  ┌─────────────────────────┐
  │  Tool Execution          │
  │  风险评分: 55（中风险）   │
  │  建议配置: 股票30-50%    │
  └───────────┬─────────────┘
              │
              ▼
  ┌─────────────────────────┐
  │  LLM Synthesis           │
  │  整合工具结果 → 自然语言  │
  └───────────┬─────────────┘
              │
              ▼
  ┌─────────────────────────┐
  │  SSE 流式输出             │
  │  + rag_sources           │
  │  + trace 记录            │
  └─────────────────────────┘
```

## Interview Highlights

### 为什么使用 PostgreSQL + pgvector？

项目同时需要关系数据和向量数据——用户、会话、消息、文档需要关系型存储，同时文档分块需要向量检索。PostgreSQL + pgvector 统一管理两类数据，支持 JOIN 查询实现按用户隔离，Docker 一键部署无需额外向量数据库。

### 为什么不用 LangChain？

为了深入理解 Agent 底层执行流程，项目自行实现了以下模块：

- **Agent Loop**：用户输入 → LLM 判断 → 工具执行 → 结果整合的完整循环
- **Tool Registry**：工具注册、Schema 生成、统一调用接口
- **Prompt 管理**：System Prompt 版本化、模板管理
- **Trace 记录**：每一步决策的输入输出、耗时、状态全量存储

### Agent 执行流程

```
用户输入 → LLM 判断任务 → 选择工具 → 执行 Tool → 结果整合 → 生成回答
```

核心代码位于 `backend/app/services/agent_service.py`，支持 Direct / Planning / Reflection 三种模式。

### RAG 流程

```
文档上传 → 解析分块 → BGE Embedding → pgvector 存储
                                          ↓
用户提问 → 向量化 → 余弦相似度 Top-K → MMR 重排 → 上下文注入 LLM
```

核心代码位于 `backend/app/services/rag_service.py` 和 `vector_service.py`。

### Agent 三种执行模式

| 模式 | 场景 | 实现 |
|------|------|------|
| **Direct** | 简单问答 | 直接 RAG 检索 + LLM 回答 |
| **Planning** | 多步骤任务 | 先规划步骤，再逐步执行 |
| **Reflection** | 需验证的任务 | 执行后自我审查，必要时重试 |

## Roadmap

- [ ] Memory 增强：对话摘要 + 长短期记忆分离
- [ ] Multi-Agent 协作：多 Agent 并行 + 结果仲裁
- [ ] 实时行情接入：基金 / 股票实时数据 API
- [ ] CI/CD：GitHub Actions 自动化测试与部署

## License

MIT © 2026 DingAng

详见 [LICENSE](LICENSE)
