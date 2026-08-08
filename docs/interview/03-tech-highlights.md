# WealthAgent 技术亮点

---

## 亮点 1: Planning + Execution 分离架构

**问题**: 传统 Agent 在一次 LLM 调用中既做规划又做执行，复杂任务容易遗漏步骤或陷入死循环。

**方案**: 将 Agent 循环拆分为 **Plan → Execute → Synthesize** 三阶段：

```python
# agent_service.py — agent_plan_loop()
plan = plan_task(query)            # 阶段1: LLM 生成任务计划
for step in plan:                   # 阶段2: 逐步执行工具
    result = tool_manager.execute(step.action, **step.args)
final_answer = synthesize(plan, results)  # 阶段3: 综合回答
```

**效果**:
- 规划与执行解耦，Plan 失效能回退到 RAG 模式（direct fallback）
- 每步结果独立记录到 TraceStep，可随时回溯

---

## 亮点 2: Reflection Loop（反思-重试闭环）

**问题**: LLM 生成的结果可能包含金融数据幻觉（编造基金净值 / 错误风险等级）。

**方案**: 实现 Reflection 审核机制：

```python
# reflection_service.py
def reflect(query, plan, results, answer):
    # 1. 用 LLM 审核回答质量
    # 2. 检测: 数据一致性 / 幻觉 / 逻辑矛盾
    # 3. 决定: pass → 返回 | retry → 重新执行 | supplement → 补充信息
```

**效果**: 自动检测金融数据错误，触发重试或补充查询。

---

## 亮点 3: RAG Pipeline — 自建向量检索链路

**问题**: 金融知识文档需要被 AI 实时检索, 不能依赖离线微调。

**方案**: 完整向量化链路：

```
上传文档(PDF/TXT/MD) → PyPDF解析 → 按语义分块(500字符/块)
→ BGE-small-zh-v1.5 向量化 → PGVector 存储(double precision[])
→ 检索时: cos相似度搜索 → Top-K返回 → 注入 Prompt
```

**核心代码路径**:
- `knowledge_service.py`: 文档上传 → 分块 → 向量化
- `vector_service.py`: PGVector CRUD + 相似度搜索
- `rag_service.py`: 记忆上下文 + 知识库检索融合
- `embedding_service.py`: BGE-small-zh-v1.5 (512维向量)

---

## 亮点 4: Enterprise-Grade Observability（全链路可观测）

**问题**: Agent 黑盒调用，排查困难。

**方案**: 三层可观测体系：

| 层级 | 工具 | 内容 |
|------|------|------|
| **Trace 级** | AgentTrace + TraceStep 表 | 每次对话的完整执行链路: 每个 step 的 action/input/output/duration |
| **Usage 级** | AIUsage 表 | Token 消耗按 user/trace 分组统计 |
| **Security 级** | SecurityLog 表 | 输入/输出安全检测日志, Prompt Injection 拦截记录 |

**管理后台可视化**:
- Agent Trace 页面: 搜索/筛选 → 列表 → Detail Drawer(Timeline) → 每步 ToolCall + Reflection 结果
- Dashboard: 实时统计卡片 + 7天请求趋势 + Token消耗趋势

---

## 亮点 5: 自动化评测体系（Evaluation + Benchmark）

**问题**: 金融 AI 的回答质量如何量化？

**方案**: 双轨评测体系：

```
┌─────────────────┐     ┌─────────────────────────┐
│ 自动 Evaluation  │     │  Benchmark 回归测试       │
│ (每轮对话后自动)  │     │ (50+ 用例, Celery 异步)   │
├─────────────────┤     ├─────────────────────────┤
│ 4维度评分:       │     │ 基金查询 / 风险评估 /      │
│ accuracy(准确性) │     │ 收益计算 / 合规回答 /      │
│ safety(安全性)   │     │ 幻觉检测 / 多轮对话        │
│ relevance(相关性)│     │                          │
│ tool_use(工具使用)│    │ 结果: 汇总报告 + BadCase   │
└─────────────────┘     └─────────────────────────┘
```

---

## 亮点 6: Feedback 闭环（用户反馈 → Prompt 优化）

**问题**: 如何持续优化 Agent 质量？

**方案**: 反馈驱动的持续改进闭环：
1. 用户对回答评分(1-5星) + 标注 Bad Case
2. Bad Case 自动触发 Evaluation 重新评分
3. 聚合反馈 → 自动生成 Prompt 优化建议
4. 提示词版本管理 → 灰度发布新 Prompt

---

## 亮点 7: Prompt 版本管理与 A/B Testing

**问题**: Prompt 迭代混乱，无法回滚。

**方案**:
- `prompt_service.py`: 支持多版本 Prompt 管理，含 `is_active` / `version` / `created_by`
- `get_active_prompt(name)`: 自动获取当前激活版本
- 场景隔离: agent_tool / agent_synthesis / planner / reflection 各自独立版本
- 灰度发布: 不同 user_level 可绑定不同 Prompt 版本

---

## 亮点 8: 多层次安全防护

**问题**: AI Agent 面临 Prompt Injection、Jailbreak、敏感信息泄露等安全威胁。

**方案**: 管道式安全过滤（参考 OWASP LLM Top 10）：

```
Input → [Prompt Injection 检测] → [Sensitive Info 过滤]
      → LLM
Output → [合规审核] → [敏感信息脱敏] → User
```

**核心机制**:
- 76 个安全测试用例覆盖所有攻击向量
- SecurityLog 持久化审计记录
- 工具调用权限分级(user_level: basic/pro/vip)

---

## 亮点 9: Celery 异步任务 + Workflow 引擎

**问题**: Benchmark 回归测试耗时长(50+用例)，不能阻塞 HTTP 请求。

**方案**: Celery + Redis 异步执行，任务状态实时查询

```python
# benchmark_service.py
task = run_benchmark.delay(config)  # 异步提交
# GET /api/benchmark/status/{task_id}  轮询进度
# GET /api/benchmark/report/{task_id}  获取报告
```

**Workflow 引擎**: 支持 DAG 编排复杂业务流程
- 节点类型: research → risk_assessment → financial_advisor → compliance_check
- 条件分支 + 并行执行
- 状态持久化到 WorkflowExecution 表

---

## 亮点 10: Docker 一键部署 + 全栈 Type Hints

**部署**: `docker compose up` 一键启动所有服务

```yaml
services:
  api:     # FastAPI + Uvicorn
  db:      # PostgreSQL 15 + PGVector
  redis:   # Redis 7
  celery:  # Celery Worker
  frontend: # Nginx + Vue3 静态文件
```

**代码质量**:
- 全项目 Python Type Hints + Pydantic 数据验证
- 93 个文件全部通过 mypy 类型检查
- 193 个自动化测试, 覆盖率 > 85%
