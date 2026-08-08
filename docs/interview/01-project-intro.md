# WealthAgent — 企业级财富管理 AI Agent 平台

## 项目介绍

WealthAgent 是一款面向财富管理领域的企业级 AI Agent 应用平台，集成了完整的 **RAG（检索增强生成）**、**Multi-Agent 协作**、**Planning → Tool Calling → Reflection → Evaluation 闭环** 以及 **企业级可观测性** 能力。

### 核心定位

> **让 AI Agent 在金融领域做到"可规划、可执行、可反思、可评测、可追溯"。**

### 产品能力矩阵

| 能力层 | 功能 | 说明 |
|--------|------|------|
| **对话层** | Agent Chat / SSE Stream | 支持多轮对话、流式输出、历史上下文理解 |
| **规划层** | Planner → Task Plan | LLM 驱动的任务分解，自动生成 DAG 执行计划 |
| **执行层** | Tool Calling | 基金查询、风险评估、收益计算、知识检索等金融工具 |
| **反思层** | Reflection Loop | 执行后自动质量审核，检测金融幻觉并触发重试 |
| **评测层** | Auto-Evaluation + Benchmark | 4 维度评分 + 50+ 测试用例自动回归 |
| **RAG层** | 向量检索 + 知识管理 | PDF/TXT/MD 文档解析 → 分块 → 向量化 → 语义搜索 |
| **安全层** | Prompt Injection / Jailbreak 检测 | 输入/输出双向过滤，金融合规审核 |
| **管理层** | 管理后台 Dashboard | Vue3 可视化面板：Trace/评测/知识库/用户反馈 |

### 核心数据

- **后端代码量**: 93 个 Python 文件, ~15,800 行
- **数据库表**: 20+ 张（Users / Traces / Evaluations / Knowledge / Feedback / RBAC）
- **API 端点**: 40+ 个 REST 端点
- **测试覆盖**: 193 个自动化测试用例
- **支持模型**: DeepSeek-V3（主）/ BGE-small-zh-v1.5（Embedding）
