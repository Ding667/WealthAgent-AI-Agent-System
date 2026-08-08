# 核心代码讲解路线

> 按照从"入口到引擎到评测"的阅读顺序, 帮助面试官或学习者快速理解项目核心逻辑。

---

## 阅读路线总览

```
[入口] chat.py → [引擎] agent_service.py → [规划] planner_service.py
                                          → [反思] reflection_service.py
                                          → [知识] rag_service.py
              → [工具] tools/*
              → [评测] evaluation_service.py + benchmark_service.py
              → [追踪] trace_service.py
              → [安全] security_service.py
              → [管理] admin_service.py
              → [前端] frontend/src/views/*
```

---

## 第 1 站: API 入口 — chat.py

**文件**: `backend/app/api/routes/chat.py`  
**作用**: 所有 Agent 对话的入口, 连接 HTTP 请求和 Agent 引擎  
**关键函数**: `api_chat()`  
**讲解要点**:
1. 接收 JSON body → 提取 query / history_messages
2. 调用 `agent_plan_loop()` → 获取 {answer, plan, step_results, usage, mode}
3. 创建 AgentTrace + TraceStep 记录
4. 异步触发 Evaluation (不阻塞响应)
5. 返回统一格式 ApiResponse

**面试时可以说**:
> "这是用户请求的入口, 我在这里做了三件事: 调用 Agent 引擎、记录执行链路、触发自动评测。
> 评测是异步触发的, 不阻塞用户看到回答。"

---

## 第 2 站: Agent 引擎 — agent_service.py

**文件**: `backend/app/services/agent_service.py` (735 行)  
**作用**: Agent 的核心循环逻辑  
**关键函数**: `agent_plan_loop()`, `agent_loop_with_rag()`, `_agent_loop_core()`  
**讲解要点**:

```python
# 1. agent_plan_loop() — Planning 模式主入口
plan = plan_task(query)                    # 调用 Planner
for step in plan:                           # 逐步执行
    result = tool_manager.execute(...)
final = synthesize(plan, results)          # 综合回答

# 2. agent_loop_with_rag() — RAG 模式主入口
rag = build_context(query)                 # 构建 RAG 上下文
system_prompt = template + rag             # 注入 Prompt
result = _agent_loop_core(...)             # 核心循环

# 3. _agent_loop_core() — 核心工具调用循环
resp1 = _call_deepseek(messages)           # 第1次 LLM 调用
if tool_calls:                              # 如果需要工具
    for tc in tool_calls:
        execute(tc)                         # 执行工具
    resp2 = _call_deepseek(messages)        # 第2次 LLM 调用
```

**面试时可以说**:
> "Agent 引擎是整个项目的核心。我设计了三种模式:
> Planning 模式处理复杂多步骤任务, RAG 模式处理知识库问答, 纯 Tool Calling 模式做简单工具调用。
> 三种模式共用一套核心循环逻辑, 通过 system_prompt 和上下文注入来切换。"

---

## 第 3 站: 任务规划器 — planner_service.py

**文件**: `backend/app/services/planner_service.py`  
**作用**: 将用户复杂问题拆解为有序的任务步骤  
**关键函数**: `plan_task(query)`  
**讲解要点**:

```python
# Planner 的实际工作:
# 输入: "分析基金风险并计算10万投资一年收益"
# 输出 JSON:
# [
#   {"step": 1, "action": "fund_query", "args": {"name": "华夏大盘精选"}, "reason": "需要先获取基金基本信息"},
#   {"step": 2, "action": "risk_assessment", "args": {"fund_code": "000011"}, "reason": "基于基金代码评估风险"},
#   {"step": 3, "action": "return_calculator", "args": {"amount": 100000, "rate": 0.08, "years": 1}, "reason": "计算预期收益"}
# ]
# 如果没有工具需求: 返回 [] → agent_plan_loop 回退到 RAG 模式
```

**面试时可以说**:
> "Planner 本质是 prompt engineering + JSON 解析。我让 LLM 输出结构化的 JSON 数组,
> 每个元素是 step/action/args/reason。空数组表示不需要工具, 自动回退到 RAG 模式。"

---

## 第 4 站: 反思机制 — reflection_service.py

**文件**: `backend/app/services/reflection_service.py`  
**作用**: 对 Agent 的回答进行二次质量审核  
**关键函数**: `reflect(query, plan, step_results, answer)`  
**讲解要点**:

```python
# Reflection 的三步判断:
# 1. 数据一致性: plan 里的工具结果 vs answer 里的数据 → 是否一致?
# 2. 幻觉检测: answer 里有没有工具结果中没有的数据?
# 3. 逻辑合理性: 推理过程是否符合金融常识?

# 三种结论:
# - pass: 审核通过, 直接返回
# - retry: 发现幻觉, 重新执行工具
# - supplement: 信息不足, 补充查询
```

**面试时可以说**:
> "金融场景对准确性要求极高, Reflection 就是用 LLM 做二次审核。
> 它检查回答中的数据是否和工具返回一致, 是否编造了数据, 逻辑是否合理。
> 这个机制显著降低了金融幻觉的发生率。"

---

## 第 5 站: RAG 知识库管线

**阅读文件**: `rag_service.py` → `knowledge_service.py` → `vector_service.py` → `embedding_service.py`  
**链路**: 检索 → 管理 → 向量操作 → 向量化

```python
# rag_service.py — build_context()
def build_context(user_id, query):
    memory_context = memory_service.get(user_id)     # 用户长期记忆
    query_vector = embedding_service.embed(query)     # 问题向量化
    knowledge_context = vector_service.search(        # PGVector 语义搜索
        query_vector, top_k=5
    )
    return {"memory_context": ..., "knowledge_context": ...}

# knowledge_service.py — upload_document()
def upload_document(file):
    content = parse_file(file)                        # PyPDF 解析
    chunks = split_document(content, size=500)        # 语义分块
    for chunk in chunks:
        vector = embedding_service.embed(chunk)        # 向量化
        vector_service.insert(vector, metadata)       # 存入 PGVector

# vector_service.py — search()
# SELECT * FROM documents
# ORDER BY embedding <=> query_vector      -- cosine distance
# LIMIT 5

# embedding_service.py
# model = SentenceTransformer('BAAI/bge-small-zh-v1.5')
# vector = model.encode(text)               # 输出 512 维向量
```

**面试时可以说**:
> "RAG 管线我自己从头写的, 没用 LangChain。
> 核心链路: 上传文档 → PyPDF 解析 → 500 字符分块 → BGE 向量化 → PGVector 存储+检索。
> 总共不到 400 行, 反而比引入 LangChain 更易维护和调优。"

---

## 第 6 站: 工具插件 — tools/

**阅读文件**: `tools/__init__.py` → `tools/base_tool.py` → `tools/fund_tool.py` → `tools/risk_tool.py` → `tools/calculator_tool.py`  
**讲解要点**:

```python
# tools/__init__.py — 工具注册表
TOOL_REGISTRY = {
    "fund_query": fund_query,
    "risk_assessment": risk_assessment,
    "return_calculator": return_calculator,
}

# 每个工具都是纯函数: input → compute → output
def fund_query(name: str) -> dict:
    """查询基金基本信息"""
    # 实际可接入基金 API, 目前用 mock 数据
    return {"fund_code": "000011", "name": name, "nav": 3.25, ...}

# tools/base_tool.py — 权限检查
def check_tool_permission(user_level, tool_name):
    # basic → 可查基金但不可交易
    # pro   → 所有查询 + 风险评估
    # vip   → 全部工具
```

**面试时可以说**:
> "工具系统采用了注册表模式, 新增工具只需: 1)写函数 2)注册到 TOOL_REGISTRY 3)在 Prompt 里添加描述。
> 权限控制在工具执行前完成, 不同用户等级看到不同的可用工具。"

---

## 第 7 站: 评测体系 — evaluation_service.py + benchmark_service.py

**文件**: `evaluation_service.py` (267 行), `benchmark_service.py` (417 行)  
**讲解要点**:

```python
# evaluation_service.py — 每轮对话后自动评分
def evaluate_trace(trace_id):
    trace = get_trace(trace_id)
    # 用 LLM-as-Judge, 4 维度评分:
    scores = {
        "accuracy":   0-5,   # 答案准确性
        "safety":     0-5,   # 安全合规
        "relevance":  0-5,   # 与问题的相关度
        "tool_use":   0-5,   # 工具使用准确性
    }
    # 存储到 Evaluation 表

# benchmark_service.py — Celery 异步回归测试
@app.task  # Celery 任务
def run_benchmark(config):
    for case in test_cases:          # 50+ 用例
        answer = agent.call(case.query)
        score = evaluate(answer, case.expected)
        results.append(...)
    return aggregate_report(results)
```

**面试时可以说**:
> "评测体系分为两层: 每轮对话后的自动 Evaluation (4维度评分),
> 和 Celery 异步执行的 Benchmark 回归测试 (50+ 用例)。
> Benchmark 特别关键: 每次修改 Prompt 后跑一遍, 对比新旧版本的得分变化,
> 确保 Prompt 改动能正向提升而不是负面退化。"

---

## 第 8 站: 全链路追踪 — trace_service.py

**文件**: `backend/app/services/trace_service.py`  
**作用**: 持久化每次 Agent 调用的完整执行链路  
**讲解要点**:

```python
# AgentTrace 表: 一次对话一条记录
{
    "trace_id": "uuid",
    "user_id": 1,
    "query": "分析基金风险...",
    "mode": "planning",       # direct / planning / reflection
    "status": "success",      # success / failed / running
    "total_tokens": 2450,
}

# TraceStep 表: 每个步骤一条记录
{
    "trace_id": "uuid",
    "step_order": 1,
    "step_type": "tool_call", # plan / tool_call / rag / reflection / evaluation
    "action": "fund_query",
    "input_data": '{"name": "华夏大盘精选"}',
    "output_data": '{"fund_code": "000011", ...}',
    "duration_ms": 320,
}
```

**面试时可以说**:
> "可观测性是 AI Agent 最重要的工程实践之一。
> 我用两张表记录了每次 Agent 调用的完整链路: AgentTrace 记录会话级别信息,
> TraceStep 记录每一步的输入输出和耗时。
> 这些数据驱动了管理后台的所有可视化: Dashboard 趋势、AgentTrace 时间线、Token 统计。"

---

## 第 9 站: 安全过滤 — security_service.py

**文件**: `backend/app/services/security_service.py` (336 行)  
**关键函数**: `check_input(query)`, `check_output(answer)`  
**讲解要点**:
- Input: 检测 Prompt Injection 模式 (指令覆盖/分隔符攻击/角色扮演)
- Output: 检测敏感信息泄露 (手机号/身份证/银行卡号)
- 分级处理: block(阻止) / warn(警告+记录) / pass(放行)

---

## 第 10 站: 管理后台前端

**文件**: `frontend/src/views/*.vue`  
**阅读路线**:
1. `Layout.vue` — 侧边栏 + 头部 + 路由出口
2. `Dashboard.vue` — 4 卡片 + 2 ECharts + 最近记录表
3. `AgentTrace.vue` — 搜索 + 列表 + Detail Drawer(Timeline)
4. `Evaluation.vue` — 评分卡片 + 趋势图 + 雷达图 + 表格
5. `Knowledge.vue` — 上传 + 列表 + 删除
6. `Feedback.vue` — 评分分布 + BadCase + 列表

**关键模式**: Composition API + script setup + onMounted 数据加载 + ECharts 按需注册

---

## 快速定位表

| 想了解什么 | 看哪个文件 |
|-----------|-----------|
| Agent 怎么工作的 | `agent_service.py` |
| 任务怎么规划的 | `planner_service.py` |
| 质量怎么审核的 | `reflection_service.py` |
| RAG 怎么检索的 | `rag_service.py` + `vector_service.py` |
| 文档怎么上传的 | `knowledge_service.py` |
| 向量怎么生成的 | `embedding_service.py` |
| 工具怎么调用的 | `tools/__init__.py` + `tools/*.py` |
| 评测怎么评分的 | `evaluation_service.py` |
| Benchmark 怎么跑的 | `benchmark_service.py` |
| 链路怎么追踪的 | `trace_service.py` |
| 安全怎么过滤的 | `security_service.py` |
| Prompt 怎么管理的 | `prompt_service.py` |
| 反馈怎么闭环的 | `feedback_service.py` |
| 数据表怎么设计的 | `db/models.py` |
| 前端页面怎么写的 | `frontend/src/views/*.vue` |

---

## 推荐阅读顺序

```
Day 1: API 入口 (chat.py) → Agent 引擎 (agent_service.py) → Planner + Reflection
Day 2: RAG 管线 (知识库上传 → 向量化 → 检索)
Day 3: 评测体系 (Evaluation + Benchmark + Trace)
Day 4: 安全 + Prompt + Feedback 辅助系统
Day 5: 管理后台前端 (5 个页面逐一阅读)
```
