# WealthAgent 技术架构图

## 系统全景架构 (ASCII)

```
┌──────────────────────────────────────────────────────────────────────────┐
│                           前端层 (Vue3)                                    │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐       │
│  │Dashboard │ │AgentTrace│ │Evaluation│ │Knowledge │ │ Feedback │       │
│  │ 仪表盘    │ │ 执行链路  │ │ 评分趋势  │ │ 知识库   │ │ 用户反馈  │       │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘       │
│       └─────────────┴────────────┴────────────┴────────────┘             │
│                              │ Axios + Vite Proxy                         │
└──────────────────────────────┼───────────────────────────────────────────┘
                               │ HTTP / SSE
┌──────────────────────────────┼───────────────────────────────────────────┐
│                      API 网关层 (FastAPI)                                  │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐            │
│  │  /chat  │ │ /traces │ │/benchmark│ │/knowledge│ │ /admin  │            │
│  │ /stream │ │ /agents │ │/feedback │ │/workflow │ │ /rbac   │            │
│  └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘ └────┬────┘            │
└───────┼───────────┼───────────┼───────────┼───────────┼─────────────────┘
        │           │           │           │           │
┌───────┴───────────┴───────────┴───────────┴───────────┴─────────────────┐
│                         核心引擎层                                         │
│                                                                           │
│  ┌──────────────────────────────────────────────────────────────┐        │
│  │                    Agent Orchestrator                          │        │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────┐ │        │
│  │  │ Planner  │→│ Execute  │→│Reflection│→│  Evaluation   │ │        │
│  │  │ 任务规划  │  │ 工具调用  │  │ 质量审核  │  │  自动评分     │ │        │
│  │  └──────────┘  └──────────┘  └──────────┘  └──────────────┘ │        │
│  └──────────────────────────────────────────────────────────────┘        │
│                                                                           │
│  ┌─────────────────────┐   ┌─────────────────────┐                       │
│  │     RAG Pipeline    │   │   Security Pipeline  │                       │
│  │  Parse → Split →    │   │  InputFilter →       │                       │
│  │  Embed → Search     │   │  OutputFilter →      │                       │
│  │  (PDF/TXT/MD)       │   │  PromptGuard         │                       │
│  └─────────────────────┘   └─────────────────────┘                       │
│                                                                           │
│  ┌─────────────────────┐   ┌─────────────────────┐                       │
│  │  Tool Manager        │   │  Workflow Engine    │                       │
│  │  fund_tool           │   │  DAG 节点编排        │                       │
│  │  risk_tool           │   │  research→risk→     │                       │
│  │  calculator_tool     │   │  advisor→compliance │                       │
│  └─────────────────────┘   └─────────────────────┘                       │
└──────────────────────────────────────────────────────────────────────────┘
                               │
┌──────────────────────────────┼───────────────────────────────────────────┐
│                          数据层                                           │
│  ┌───────────┐ ┌───────────┐ ┌───────────┐ ┌───────────┐                │
│  │PostgreSQL │ │  PGVector │ │  Celery   │ │   Redis   │                │
│  │  主存储    │ │ 向量检索  │ │  异步任务  │ │ 消息队列   │                │
│  │ 20+ tables│ │ cos相似度 │ │ benchmark │ │  Celery   │                │
│  └───────────┘ └───────────┘ └───────────┘ └───────────┘                │
└──────────────────────────────────────────────────────────────────────────┘
```

## Mermaid 架构图（可渲染）

```mermaid
graph TB
    subgraph Frontend["前端层 (Vue3 + Element Plus + ECharts)"]
        DASH["Dashboard 仪表盘"]
        TRACE["Agent Trace"]
        EVAL["Evaluation 评测"]
        KB["Knowledge 知识库"]
        FB["Feedback 反馈"]
    end

    subgraph API["API 网关 (FastAPI)"]
        CHAT["/chat /chat_stream"]
        ADMIN["/admin/*"]
        KNOWLEDGE["/knowledge/*"]
        WORKFLOW["/workflow/*"]
        TRACES["/traces/*"]
    end

    subgraph Engine["Agent 引擎层"]
        direction TB
        PLANNER["Planner 规划器"] --> EXEC["Tool Calling 执行"]
        EXEC --> REFLECT["Reflection 反思"]

        RAG["RAG Pipeline<br/>PDF/TXT/MD → Embedding"]
        SEC["Security Pipeline<br/>InputFilter → OutputFilter"]
        WF["Workflow Engine<br/>DAG 节点编排"]
        EVAL_SVC["Evaluation Service<br/>4维度自动评分"]
    end

    subgraph Data["数据层"]
        PG[("PostgreSQL<br/>主存储 + PGVector")]
        REDIS[("Redis<br/>Celery Broker")]
        CELERY["Celery Worker<br/>异步任务"]
    end

    Frontend -->|"Axios/SSE"| API
    API --> Engine
    Engine --> Data
    CHAT --> PLANNER
    CHAT --> RAG
    CHAT --> SEC
    ADMIN --> PG
    TRACES --> PG
    KNOWLEDGE --> RAG
    CELERY --> REDIS
    CELERY --> PG

    style Frontend fill:#42b883,color:#fff
    style API fill:#009688,color:#fff
    style Engine fill:#e67e22,color:#fff
    style Data fill:#34495e,color:#fff
```

## 数据流时序图 (Agent Reflection Loop)

```mermaid
sequenceDiagram
    participant U as User
    participant API as FastAPI
    participant P as Planner
    participant T as Tool Manager
    participant R as Reflection
    participant E as Evaluation
    participant DB as PostgreSQL

    U->>API: POST /chat (query)
    API->>API: Security Input Check
    API->>P: plan_task(query)
    P->>P: LLM 任务分解
    P-->>API: Plan [steps...]
    API->>DB: CREATE AgentTrace

    loop 每个步骤
        API->>T: execute(tool, args)
        T->>T: 权限检查
        T-->>API: result
        API->>DB: INSERT TraceStep
    end

    API->>R: reflect(plan, results)
    R->>R: 质量审核 + 幻觉检测
    alt 需要重试
        R-->>API: retry_needed=true
        API->>T: re-execute
    end

    API->>API: Security Output Check
    API-->>U: SSE Stream / JSON Response
    API->>E: auto_evaluate(trace)
    E->>E: 4维度评分
    E->>DB: INSERT Evaluation
```

## 技术栈全景图

```
┌─────────────────────────────────────────────────────┐
│                    前端技术栈                         │
│  Vue 3.5  │  Element Plus 2.9  │  ECharts 5.5      │
│  Vue Router 4  │  Axios  │  Vite 6                  │
├─────────────────────────────────────────────────────┤
│                    后端技术栈                         │
│  FastAPI  │  SQLAlchemy 2  │  Pydantic 2            │
│  DeepSeek-V3 API  │  sentence-transformers          │
│  PyPDF  │  python-jose (JWT)  │  Celery 5           │
├─────────────────────────────────────────────────────┤
│                    数据技术栈                         │
│  PostgreSQL 15  │  PGVector (double precision[])    │
│  Redis 7  │  Celery (异步 + 定时任务)                │
├─────────────────────────────────────────────────────┤
│                    部署技术栈                         │
│  Docker  │  Docker Compose  │  Uvicorn               │
│  Nginx (反代)  │  GitHub Actions (CI)               │
└─────────────────────────────────────────────────────┘
```
