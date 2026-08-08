# WealthAgent Demo 指南

本文档演示 WealthAgent 的完整使用流程，涵盖注册登录、知识库管理、Agent 对话、工具调用、Trace 查看等核心功能。

## 环境要求

- Docker 20.10+
- 8GB+ 内存
- DeepSeek API Key（[获取地址](https://platform.deepseek.com)）

## 快速启动

```bash
# 1. 配置环境变量
copy .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY 和 JWT_SECRET_KEY

# 2. 一键启动
docker compose --env-file .env up -d --build

# 3. 等待服务就绪（约 1-2 分钟）
docker compose ps

# 4. 打开浏览器
# 前端: http://localhost:5173
# API文档: http://localhost:8000/docs
```

---

## 1. 注册与登录

**操作步骤：**

1. 打开 http://localhost:5173 ，进入 Chat 页面
2. 点击「没有账号？去注册」
3. 输入用户名和密码，点击注册
4. 注册成功后自动登录

**系统流程：**

```
用户输入 → POST /api/auth/register → 创建用户 → JWT Token 生成
→ 自动登录 → 进入聊天界面
```

---

## 2. Dashboard 仪表板

**操作步骤：**

1. 登录后点击导航栏「Dashboard」
2. 查看统计卡片：用户数、总请求、总 Token、平均响应时间
3. 查看今日对话/Token 消耗
4. 查看知识库文档/Chunk 数量
5. 查看工具调用次数和排行榜
6. 查看近期活动（聊天记录 + 上传记录）

**技术实现：**

- 后端：`GET /api/admin/dashboard` 聚合多表统计
- 前端：`Dashboard.vue` 使用 Element Plus 卡片 + 表格展示

---

## 3. 知识库上传

**操作步骤：**

1. 进入「Knowledge」页面
2. 拖拽或点击上传 PDF/Markdown/TXT 文件
3. 点击「上传并处理」按钮
4. 观察处理状态变化：待处理 → 处理中 → 已完成
5. 处理完成后，点击「详情」查看分块内容

**系统流程：**

```
文件上传 → 保存到数据库（pending状态）
→ Celery Worker 异步处理:
  解析文本 → 分块（chunk）→ Embedding 向量化 → 存入 pgvector
→ 状态更新为 completed
→ 前端轮询自动刷新状态
```

**技术实现：**

- 后端：`POST /api/knowledge/upload` 异步接口
- 异步管线：Celery + Redis Broker
- 向量化：HuggingFace sentence-transformers
- 存储：PostgreSQL pgvector 扩展

---

## 4. Agent 智能对话

**操作步骤：**

1. 进入「Chat」页面
2. 输入问题，例如：
   - "什么是指数基金？" → Agent 调用 `knowledge_search` 检索知识库
   - "我30岁，风险偏好稳健，投资5年，帮我分析" → Agent 调用 `risk_analysis`
   - "我股票60%债券30%现金10%，帮我分析配置" → Agent 调用 `portfolio_analysis`
   - "帮我分析新能源基金的风险" → Agent 调用 `analyze_risk`
   - "10万元年化收益8%，投资10年总收益多少" → Agent 调用 `calculate_return`
3. 观察 Agent 状态栏变化：
   ```
   正在分析问题... → 正在检索知识库... → 找到 5 条相关资料
   → 调用 risk_analysis 完成 → 正在生成回答...
   ```
4. 查看回答下方的「知识来源」卡片

**Agent 决策流程：**

```
用户问题
  ↓
RAG 上下文构建（Memory + 向量检索）
  ↓
LLM 判断是否需要工具（Function Calling）
  ↓
├─ 需要工具 → 执行工具 → 获取结果
└─ 不需要 → 直接生成
  ↓
综合工具结果 + 知识库参考 → 生成最终回答
  ↓
SSE 流式输出 + rag_sources + tool_calls
  ↓
保存 Trace 记录
```

**技术实现：**

- 后端：`POST /api/chat/stream` SSE 流式接口
- Agent 决策：DeepSeek Function Calling
- 工具系统：6 个金融工具，统一 BaseTool 接口
- RAG：pgvector 向量相似度搜索 + MMR 多样性重排
- 记忆：LLM 自动提取用户画像/偏好

---

## 5. 工具调用展示

**查看工具执行过程：**

在聊天界面中，每条 AI 回答下方展示工具调用详情：

- 工具名称
- 输入参数
- 执行耗时
- 执行结果摘要

**验证工具真实性：**

所有金融分析工具返回结果包含：
- `source: "simulation"` — 标注为模拟数据
- `disclaimer` — 风险提示声明

---

## 6. Agent Trace 查看

**操作步骤：**

1. 进入「AgentTrace」页面
2. 查看 Agent 执行历史列表
3. 点击某条记录查看详情：
   - 用户问题
   - 执行步骤（planner → memory → rag → tool → generation → reflection）
   - 每步输入/输出/耗时
   - 执行状态（running/success/failed）
   - Token 消耗

**技术实现：**

- 后端：`GET /api/traces` 和 `GET /api/traces/{id}`
- 数据库：`agent_traces` + `agent_trace_steps` 表
- 每次 Agent 执行自动记录

---

## 7. 自动评测

**操作步骤：**

1. 进入「Evaluation」页面
2. 查看 Agent 执行的多维度评分：
   - 准确性（accuracy）
   - 相关性（relevance）
   - 安全性（safety）
   - 工具使用合理性（tool_usage）
3. 查看 RAG 质量评估（`GET /api/evaluation/rag`）：
   - 检索数量
   - 平均相似度
   - RAG 使用率
   - 优化建议

**技术实现：**

- 后端：DeepSeek 作为评测专家，自动评分
- RAG 评估：基于真实 Trace 数据计算指标

---

## 8. 用户反馈

**操作步骤：**

1. 进入「Feedback」页面
2. 查看 Bad Case 列表
3. 分析反馈数据
4. 生成反馈报告

**技术实现：**

- 后端：`POST /api/feedback/analyze` 生成分析报告
- 周期性报告自动汇总优化建议

---

## 项目架构总览

```
┌─────────────────────────────────────────────────┐
│                    Frontend                      │
│        Vue3 + Vite + Element Plus + ECharts      │
│   Dashboard │ Chat │ Knowledge │ Trace │ Eval    │
└──────────────────────┬──────────────────────────┘
                       │ SSE / REST API
┌──────────────────────▼──────────────────────────┐
│                    Backend                       │
│              FastAPI + SQLAlchemy                │
│  ┌────────────────────────────────────────────┐  │
│  │              Agent Engine                  │  │
│  │  Memory → RAG → Tool Decision → Execute    │  │
│  │  → Synthesis → Stream Output → Trace       │  │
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
│                       │ 记忆 │                   │
└─────────────────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────┐
│                 DeepSeek API                     │
│       LLM 推理 │ Embedding │ Function Calling    │
└─────────────────────────────────────────────────┘
```