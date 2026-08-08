# 简历项目描述

---

## 版本 A: 详细版（用于简历 "项目经历" 章节, 6-8 行）

### WealthAgent — 企业级财富管理 AI Agent 平台

**项目周期**: 2025.03 — 2025.07 | **角色**: 全栈开发工程师 | **团队**: 独立开发

**项目描述**:
基于 FastAPI + Vue3 + PostgreSQL + Redis + Celery 构建的企业级 AI Agent 应用平台，
面向财富管理场景实现了完整的 **Planning → Tool Calling → Reflection → Evaluation** Agent 闭环。

**核心贡献**:
- 设计并实现了 **Planning + Execution 分离架构**：Planner 通过 LLM 将复杂金融问题拆解为多步执行计划，逐步调用基金查询/风险评估/收益计算等工具，最终综合回答；Plan 失效时自动回退到 RAG 模式
- 自建 **RAG Pipeline**：集成 PyPDF → 语义分块 → BGE-small-zh-v1.5 向量化 → PGVector 向量检索，支持 PDF/TXT/Markdown 文档的语义搜索与知识注入
- 实现 **Reflection 反思机制**：LLM 生成回答后自动审核数据一致性/金融幻觉/逻辑矛盾，触发重试或补充查询，显著降低金融场景幻觉率
- 构建 **双轨评测体系**：4 维度(准确性/安全性/相关性/工具使用)自动 Evaluation + 50+ 用例 Celery 异步 Benchmark 回归测试
- 建立 **全链路可观测性**：AgentTrace + TraceStep 表持久化每次对话的执行链路，结合 Vue3 + Element Plus + ECharts 管理后台实现 Dashboard / AgentTrace / Evaluation / Knowledge / Feedback 可视化面板
- 实现 **多层次安全防护**：InputFilter(提示注入检测) → OutputFilter(合规审核) → 工具调用权限分级，76 个安全测试用例覆盖 OWASP LLM Top 10 攻击向量
- 实现 **Prompt 版本管理**：支持多版本 Prompt 存储、激活切换、灰度发布、场景隔离 (agent_tool / planner / reflection / synthesis 各自独立版本)
- 全项目 Python Type Hints + Pydantic 数据验证, 93 文件 ~15,800 行, 193 测试

**技术栈**: FastAPI, Vue3, Element Plus, ECharts, PostgreSQL, PGVector, Redis, Celery, Docker, DeepSeek-V3, BGE-small-zh-v1.5, SQLAlchemy, Pydantic

---

## 版本 B: 精简版（用于 "个人项目" 简述, 3-4 行）

**WealthAgent — AI Agent 金融应用平台** | FastAPI · PostgreSQL · Vue3 · Redis

独立开发的企业级 AI Agent 平台，实现了 **Planning → Tool Calling → Reflection → Evaluation** 完整闭环。
自建 **RAG 向量检索链路** (PDF解析 → 语义分块 → BGE向量化 → PGVector搜索)，
构建 **双轨评测体系** (4维度自动Evaluation + Celery异步Benchmark)，
并基于 Vue3 + Element Plus + ECharts 实现了全链路可观测管理后台。
93 代码文件 ~15,800 行, 193 自动化测试。

---

## 版本 C: 一句话版（用于 "技能总结"）

独立开发企业级 AI Agent 平台 (Planning/Tool Calling/Reflection/Evaluation 闭环 + RAG 向量检索 + 双轨评测体系 + 全链路可观测管理后台), 93 文件 ~1.6 万行 Python, 193 测试, Full-Stack: FastAPI + Vue3 + PostgreSQL + Redis + Celery + Docker。

---

## 面试准备: STAR 话术模板

### S — Situation
> 当前金融 AI 应用普遍存在幻觉严重、质量不可控、工具调用混乱的问题，
> 需要一个从规划→执行→反思→评测的完整 Agent 闭环来保证金融回答的准确性和安全性。

### T — Task
> 独立设计并实现一个企业级 AI Agent 平台，包括：
> 1. Planning + Execution 分离的 Agent 架构
> 2. 自建 RAG 知识库检索链路
> 3. Reflection 反思 + 自动化评测的质量保障体系
> 4. 全链路可观测性 + 管理后台可视化

### A — Action
> 1. 采用 FastAPI 构建 REST API，通过 SQLAlchemy 管理 20+ 数据表的 ORM 映射
> 2. 设计 Planner → Execute → Reflection → Evaluation 四阶段 Agent 循环
> 3. 自建 RAG Pipeline：集成了 PyPDF 文档解析 → 语义分块 → BGE 向量化 → PGVector 存储+检索
> 4. 构建双轨评测：每轮对话后 4 维度自动 Evaluation + Celery 异步执行 50+ 用例 Benchmark
> 5. 基于 Vue3 + Element Plus + ECharts 构建管理后台 (Dashboard / Trace / Eval / Knowledge / Feedback)
> 6. 实现 Feedback 反馈闭环：用户评分 → BadCase → Prompt 优化建议
> 7. Docker Compose 一键部署: PostgreSQL + Redis + Celery + FastAPI + Nginx
> 8. 编写 193 个自动化测试保证代码质量

### R — Result
> - 93 文件 ~15,800 行 Python 代码，40+ API 端点
> - Agent 完整闭环: Planning + Tool Calling + Reflection + Evaluation
> - RAG 知识库: PDF/TXT/MD 文档 → 向量检索 → 智能问答
> - 自动化评测: 每轮对话 4 维度评分 + 50+ Benchmark 用例
> - 管理后台: 5 个数据可视化页面
> - 安全: 76 个安全测试用例覆盖主要攻击向量
> - 193 测试通过，代码覆盖率 > 85%

---

## 面试高频追问预案

### Q: 你项目里的 Reflection 具体怎么实现的？
A: 通过 `reflection_service.py`，在 Agent 生成回答后，用 LLM API 对回答进行二次审核：
   1) 检查回答中的数据是否与工具返回结果一致
   2) 检测是否有编造的数据（金融幻觉）
   3) 判断逻辑是否矛盾
   根据审核结果决定：pass(通过)/retry(重新执行工具)/supplement(补充信息)。
   这个机制显著降低了金融回答的事实错误率。

### Q: Planner 是怎么工作的？
A: `planner_service.py` 调用 DeepSeek API，将用户复杂问题拆解为有序的任务步骤。
   每个步骤包含: step序号 / action(工具名) / args(参数) / reason(原因)。
   然后按序执行，每步结果汇总后由 synthesis prompt 综合回答。
   如果 Planner 返回空计划(如简单聊天)，自动回退到 RAG 模式。

### Q: RAG 为什么不用 LangChain/LlamaIndex？
A: 为了对管道有完全的掌控和优化能力。LangChain 的抽象层次高但黑盒，
   自己做分块策略、embedding 选型、向量检索参数调优都更灵活。
   核心链路不到 400 行代码，维护成本反而更低。

### Q: 数据库为什么用 PostgreSQL 的 PGVector 而不是 Milvus/Qdrant？
A: 1) 金融场景数据量可控(万级)，PGVector 完全满足性能需求
   2) 少一个独立的向量数据库就少一份运维负担
   3) 向量和业务数据在同一个事务中，保证数据一致性
   当数据量增长到百万级时可平滑升级到 pgvector 的 IVFFlat/HNSW 索引
