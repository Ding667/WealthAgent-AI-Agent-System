# WealthAgent — AI 财富管理助手

> 基于 **RAG + Tool Calling + Reflection** 的金融领域智能 Agent 系统。
> 不依赖 LangChain，自研 Agent 架构，支持知识库检索、工具调用、自动评测和长期记忆。

WealthAgent 是一个基于 **RAG + Tool Calling + Reflection** 的金融领域智能 Agent 系统。不依赖 LangChain，自研 Agent 架构，支持知识库检索、工具调用、自动评测和长期记忆。核心特性：

- **自研 Agent 引擎**：Direct / Planning / Reflection 三种执行模式
- **RAG 知识库**：PostgreSQL + pgvector 向量检索 + MMR 重排
- **Tool Calling**：6 个金融工具（基金查询、风险分析、资产配置、收益计算等）
- **自动评测**：四维评分（准确性、相关性、安全性、工具使用合理性）
- **可观测性**：Agent Trace 全链路追踪 + Prometheus + Grafana 监控

## 技术架构

```
┌─────────────────────────────────────────────────┐
│                    Frontend                      │
│        Vue3 + Vite + Element Plus + ECharts      │
│   Dashboard │ Chat │ Knowledge │ AgentTrace │ ... │
└──────────────────────┬──────────────────────────┘
                       │ SSE / REST API
┌──────────────────────▼──────────────────────────┐
│                    Backend                       │
│              FastAPI + SQLAlchemy                │
│  ┌────────────────────────────────────────────┐  │
│  │              Agent Engine                  │  │
│  │  User Query → LLM Decision → Tool Calling  │  │
│  │         → Result Integration → Answer      │  │
│  └────────────────────────────────────────────┘  │
│  ┌──────────┐ ┌──────────┐ ┌────────────────┐   │
│  │  RAG 检索 │ │ 6 Tools  │ │  Prompt 管理   │   │
│  │ pgvector │ │ Fund/Risk│ │  版本化/模板    │   │
│  │ 向量搜索  │ │/Portfolio│ │                 │   │
│  └──────────┘ └──────────┘ └────────────────┘   │
└──────────────────────┬──────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────┐
│                 PostgreSQL 16                    │
│  用户 │ 会话 │ 消息 │ 文档 │ 向量 │ Trace │ 评测  │
└─────────────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────┐
│                 DeepSeek API                     │
│       LLM 推理 │ Embedding │ Function Calling    │
└─────────────────────────────────────────────────┘
```

## 项目结构

```
WealthAgent/
├── frontend/                    # Vue3 前端
│   ├── src/
│   │   ├── api/                 # API 接口层 (chat.js, admin.js, http.js)
│   │   ├── views/               # 页面组件
│   │   │   ├── Dashboard.vue    # 仪表板（统计图表）
│   │   │   ├── ChatView.vue     # 智能对话（SSE 流式 + Agent 过程）
│   │   │   ├── Knowledge.vue    # 知识库管理（上传/解析/向量化）
│   │   │   ├── AgentTrace.vue   # Agent 执行追踪
│   │   │   ├── Evaluation.vue   # 自动评测面板
│   │   │   └── Feedback.vue     # 用户反馈管理
│   │   ├── router/              # Vue Router 路由
│   │   └── components/          # 公共组件
│   ├── vite.config.js
│   └── Dockerfile
├── backend/                     # FastAPI 后端
│   ├── app/
│   │   ├── api/routes/          # API 路由
│   │   │   ├── chat.py          # 聊天接口（非流式）
│   │   │   ├── chat_stream.py   # SSE 流式聊天 + Agent 决策
│   │   │   ├── knowledge.py     # 知识库 CRUD
│   │   │   ├── conversations.py # 会话管理
│   │   │   ├── traces.py        # Agent Trace 查询
│   │   │   ├── evaluations.py   # 评测接口
│   │   │   └── feedback.py      # 反馈接口
│   │   ├── services/            # 业务服务层
│   │   │   ├── agent_service.py # Agent 核心逻辑
│   │   │   ├── rag_service.py   # RAG 检索服务
│   │   │   ├── vector_service.py# pgvector 向量搜索
│   │   │   ├── knowledge_service.py # 文档解析/分块/Embedding
│   │   │   ├── prompt_service.py# Prompt 模板管理
│   │   │   └── tools/           # 6 个金融工具
│   │   │       ├── knowledge_tool.py      # 知识库搜索
│   │   │       ├── fund_tool.py           # 基金信息查询
│   │   │       ├── risk_tool.py           # 基金风险分析
│   │   │       ├── risk_analysis_tool.py  # 个人风险评测
│   │   │       ├── portfolio_analysis_tool.py # 资产配置分析
│   │   │       └── calculator_tool.py     # 收益计算
│   │   ├── core/                # 配置/日志/安全
│   │   ├── db/                  # 数据库模型 & 会话
│   │   └── tasks/               # Celery 异步任务
│   ├── requirements.txt
│   └── Dockerfile
├── knowledge_base/              # 内置知识库文档（32篇）
│   ├── fund_basics/             # 基金基础知识
│   ├── asset_allocation/        # 资产配置策略
│   ├── investment_analysis/     # 投资分析方法
│   ├── wealth_management/       # 财富管理理念
│   └── financial_safety/        # 金融安全与合规
├── db/init/                     # 数据库初始化脚本
├── docker-compose.yml           # 一键编排
├── .env.example                 # 环境变量模板
└── README.md
```

## 核心功能

### 1. 智能对话（Agent + RAG）
- **SSE 流式输出**：实时打字效果
- **Agent 决策链**：用户问题 → LLM 判断 → 工具选择 → 工具执行 → 结果整合 → 最终回答
- **RAG 知识库检索**：基于 pgvector 的向量相似度搜索 + MMR 多样性重排
- **知识来源追踪**：每次回答显示引用的文档、分块和匹配度
- **Markdown 渲染**：支持标题、列表、表格、代码块

### 2. 6 个金融工具
| 工具 | 功能 | 数据来源 |
|------|------|----------|
| `knowledge_search` | 搜索知识库专业知识 | 向量检索 |
| `get_fund_info` | 查询基金基本信息 | 模拟数据 |
| `analyze_risk` | 分析基金风险指标 | 模拟数据 |
| `risk_analysis` | 个人风险承受评测 | 算法模型 |
| `portfolio_analysis` | 资产配置分析与建议 | 算法模型 |
| `calculate_return` | 复利收益计算 | 数学公式 |

> 所有工具返回均包含 `source: "simulation"` 和 `disclaimer` 字段，明确标注模拟数据。

### 3. 知识库管理
- 支持 PDF / Markdown / TXT 上传
- 异步处理管线：解析 → 分块 → Embedding → 向量存储
- 文档状态实时轮询
- 分块内容预览

### 4. Agent 执行追踪
- 每次对话记录完整的 Agent 执行链路
- 追踪维度：步骤类型、工具名称、输入输出、耗时、状态
- 可视化展示工具调用过程

### 5. 自动评测
- 多维度评分：准确性、相关性、安全性、工具使用合理性
- 周期性反馈报告生成

## 快速启动

### 环境要求

- Docker >= 24.0 + Docker Compose >= 2.20
- 或 Python 3.10+ + Node 18+ (本地开发)

### 方式一：Docker Compose（推荐）

```bash
# 1. 克隆项目
git clone https://github.com/<your-username>/WealthAgent.git
cd WealthAgent

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 DeepSeek API Key

# 3. 构建并启动全部服务
docker compose up -d --build
```

**访问地址：**
- 前端：http://localhost:5173
- 后端 API 文档 (Swagger)：http://localhost:8000/docs
- 健康检查：http://localhost:8000/api/health

完整部署文档：[docs/deployment.md](docs/deployment.md)

### 方式二：本地开发

**后端**（需 Python 3.10+）：

```bash
cd backend
cp .env.example .env  # 编辑填入配置
pip install -r requirements.txt
uvicorn app.main:app --reload
```

**前端**（需 Node 18+）：

```bash
cd frontend
npm install
npm run dev
```

**数据库**（只启动 Postgres）：

```bash
docker compose up -d postgres
```

## 系统截图

| 智能对话 | Dashboard | Agent Trace | 评测分析 |
|---------|-----------|-------------|---------|
| ![chat](docs/images/screenshot_chat_response.png) | ![dashboard](docs/images/dashboard_screenshot_new.png) | ![trace](docs/images/trace_screenshot_new.png) | ![eval](docs/images/evaluation_screenshot_new.png) |

## Demo 流程

### 1. 注册登录
打开 http://localhost:5173 ，进入 Chat 页面，注册账号并登录。

### 2. 上传知识库文档
进入 Knowledge 页面，上传基金/投资相关的 PDF 或 Markdown 文档。

### 3. 体验 RAG 问答
在 Chat 页面提问：
- "什么是指数基金？" → Agent 调用 `knowledge_search` 检索知识库
- 回答下方显示知识来源卡片

### 4. 体验 Agent 工具调用
- "帮我分析新能源基金的风险" → Agent 调用 `analyze_risk`
- "我30岁，风险偏好稳健，投资5年，请分析" → Agent 调用 `risk_analysis`
- "我股票60%债券30%现金10%，帮我分析配置" → Agent 调用 `portfolio_analysis`
- "10万元年化收益8%，投资10年收益多少" → Agent 调用 `calculate_return`

### 5. 查看 Agent 执行过程
在聊天界面观察 Agent 状态栏变化：
```
正在分析问题... → 正在检索知识库... → 调用 risk_analysis 完成 → 正在生成回答...
```

### 6. 查看 Agent Trace
进入 AgentTrace 页面，查看每次对话的完整执行追踪。

## Agent 调用流程

```
用户输入: "我25岁，风险偏好稳健，怎么配置资产？"
                │
                ▼
    ┌──────────────────────┐
    │   Agent System Prompt │
    │   判断用户需求         │
    │   选择合适工具         │
    └──────────┬───────────┘
               │
               ▼
    ┌──────────────────────┐
    │   LLM Function Call   │
    │   → risk_analysis     │
    │   age=25, period=5,   │
    │   preference=稳健     │
    └──────────┬───────────┘
               │
               ▼
    ┌──────────────────────┐
    │   Tool Execution      │
    │   风险评分: 55        │
    │   风险等级: 中风险    │
    │   建议配置: 股30-50%  │
    └──────────┬───────────┘
               │
               ▼
    ┌──────────────────────┐
    │   LLM Synthesis       │
    │   整合工具结果         │
    │   生成自然语言回答     │
    └──────────┬───────────┘
               │
               ▼
    ┌──────────────────────┐
    │   SSE 流式输出        │
    │   + rag_sources       │
    │   + tool_calls        │
    │   + Trace 记录         │
    └──────────────────────┘
```

## 项目亮点

1. **自研 Agent 架构**：不依赖 LangChain，自主实现 Tool Calling 决策流程
2. **RAG + Agent 深度融合**：知识库检索与工具调用协同工作
3. **完整的可观测性**：Agent Trace 记录每一步执行细节，支持自动评测
4. **模拟数据透明标注**：所有金融工具明确标注 `source: simulation`，避免误导
5. **产品级前端体验**：SSE 流式输出、Agent 状态可视化、Markdown 渲染、知识来源展示
6. **Docker 一键部署**：前后端 + 数据库 + Celery 全容器化编排
7. **异步处理管线**：文档上传后由 Celery Worker 异步解析/分块/向量化
8. **Prompt 版本化管理**：支持多版本 Prompt 模板的激活/归档/回滚

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue3 + Vite + Element Plus + ECharts + marked |
| 后端 | Python FastAPI + SQLAlchemy + Celery |
| 数据库 | PostgreSQL 16 + pgvector |
| AI | DeepSeek API (LLM + Embedding) |
| 部署 | Docker Compose + Nginx |
| 监控 | Prometheus + Grafana (可选) |

## 环境变量

参考 `.env.example`：

```env
# DeepSeek API
DEEPSEEK_API_KEY=sk-xxxxxxxx
DEEPSEEK_BASE_URL=https://api.deepseek.com

# PostgreSQL
POSTGRES_USER=wealthagent
POSTGRES_PASSWORD=wealthagent
POSTGRES_DB=wealthagent

# JWT
JWT_SECRET_KEY=your-secret-key
```

## 后续规划

- [ ] **Memory 增强**：对话摘要 + 长短期记忆分离
- [ ] **Multi-Agent 协作**：多个专业 Agent 并行执行 + 结果仲裁
- [ ] **实时行情接入**：基金/股票实时数据 API
- [ ] **更多文档格式**：Word / Excel / HTML 解析支持
- [ ] **用户画像**：基于历史对话的风险偏好学习
- [ ] **Fine-tuning 支持**：领域微调模型评估对比
- [ ] **CI/CD**：GitHub Actions 自动化测试与部署

## License

MIT © 2025 Ding Ang

详见 [LICENSE](LICENSE)