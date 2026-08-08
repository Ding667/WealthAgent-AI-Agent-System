# Agent 架构设计文档

## 概述

WealthAgent 采用自研的 Agent 架构，**不依赖 LangChain 等第三方 Agent 框架**，直接基于 DeepSeek Function Calling API 实现工具调用决策闭环。

## 为什么是 Agent 而非普通 Chatbot

| 特征 | 普通 Chatbot | WealthAgent Agent |
|------|-------------|------------------|
| 决策方式 | LLM 直接生成回答 | LLM 先判断需求 → 选择工具 → 执行 → 整合结果 |
| 工具调用 | 无 | 6 个金融专用工具 + Function Calling |
| 外部知识 | 仅依赖模型训练数据 | RAG 实时检索 + 上下文注入 |
| 执行追踪 | 无 | 每步记录 (type/input/output/duration) |
| 质量评估 | 无 | 四维自动评测 (准确性/相关性/安全性/工具使用) |
| 自我纠错 | 无 | Reflection 模式自我反思 + 重试 |
| 长期记忆 | 无 | 对话记忆自动提取 + 语义检索 |

## 整体架构

```
┌──────────────────────────────────────────────────────┐
│                    用户输入                           │
└────────────────────────┬─────────────────────────────┘
                         │
┌────────────────────────▼─────────────────────────────┐
│                  API Layer                            │
│   chat.py (非流式)  │  chat_stream.py (SSE 流式)      │
└────────────────────────┬─────────────────────────────┘
                         │
┌────────────────────────▼─────────────────────────────┐
│               Agent Service                           │
│   ┌─────────────────────────────────────────────┐    │
│   │  Mode Selection                              │    │
│   │  ┌──────┐  ┌──────────┐  ┌────────────┐    │    │
│   │  │direct│  │ planning │  │ reflection │    │    │
│   │  └──┬───┘  └────┬─────┘  └─────┬──────┘    │    │
│   │     │            │              │            │    │
│   │     ▼            ▼              ▼            │    │
│   │  ┌──────────────────────────────────────┐   │    │
│   │  │        DeepSeek Function Calling      │   │    │
│   │  │   System Prompt + Tools Definition    │   │    │
│   │  └──────────────┬───────────────────────┘   │    │
│   └─────────────────│───────────────────────────┘    │
└─────────────────────│────────────────────────────────┘
                      │
         ┌────────────┼────────────┐
         ▼            ▼            ▼
   ┌─────────┐ ┌──────────┐ ┌──────────┐
   │  RAG    │ │  Tools   │ │  LLM     │
   │ 检索    │ │  执行    │ │  生成    │
   └────┬────┘ └────┬─────┘ └────┬─────┘
        │           │            │
        ▼           ▼            ▼
   ┌─────────────────────────────────────────┐
   │            Response + Trace              │
   │  SSE 流式输出 + rag_sources + tool_calls │
   └─────────────────────────────────────────┘
                      │
         ┌────────────┼────────────┐
         ▼            ▼            ▼
   ┌─────────┐ ┌──────────┐ ┌──────────┐
   │  Trace  │ │Evaluation│ │  Memory  │
   │  记录   │ │  评测    │ │  提取    │
   └─────────┘ └──────────┘ └──────────┘
```

## 三种执行模式

### 1. Direct 模式（默认）

直接调用 LLM + Function Calling，适合大多数场景。

```
用户提问 → System Prompt → LLM 决策 → Tool 执行 → 结果整合 → 回答
```

**核心代码**: `agent_service.py` → `agent_loop()` / `agent_loop_with_rag()`

### 2. Planning 模式

先规划再执行，适合复杂多步骤任务。

```
用户提问 → Planner 生成计划 → 逐步执行 → 检查 → 汇总 → 回答
```

**核心代码**: `planner_service.py`

### 3. Reflection 模式

执行后自我反思，发现问题自动重试。

```
用户提问 → Agent 执行 → Reflection 评估 → 满意? → 是: 回答
                                         → 否: 反馈修正 → 重新执行
```

**核心代码**: `reflection_service.py`

## Tool 机制

### 工具注册

所有工具继承 `BaseTool` 基类，通过 `ToolManager` 单例统一管理：

```python
from app.services.tools import ToolManager

# 注册工具
tool_manager.register(KnowledgeSearchTool())
tool_manager.register(FundTool())

# 获取工具定义（传给 DeepSeek API）
TOOL_DEFINITIONS = [t.to_openai_schema() for t in tool_manager.list_tools()]
```

### 6 个金融工具

| 工具 | 功能 | 实现 |
|------|------|------|
| `knowledge_search` | 搜索知识库专业知识 | pgvector 向量检索 |
| `get_fund_info` | 查询基金基本信息 | 模拟数据 |
| `analyze_risk` | 分析基金风险指标 | 模拟数据 |
| `risk_analysis` | 个人风险承受评测 | 算法模型 |
| `portfolio_analysis` | 资产配置分析 | 算法模型 |
| `calculate_return` | 复利收益计算 | 数学公式 |

### 工具调用流程

```
LLM 返回 function_call
  → Agent 解析 tool_name + arguments
    → ToolManager.execute(name, **args)
      → BaseTool.run(**args) 执行
        → 返回结构化结果 (含 source + disclaimer)
          → 注入消息历史
            → LLM 基于工具结果生成最终回答
```

## RAG 集成

Agent 在执行前自动检索知识库，将相关内容注入系统提示：

```python
# agent_loop_with_rag() 流程
rag_context = build_context(user_message)  # 检索 + MMR
system_prompt = build_system_prompt(rag_context)  # 注入上下文
messages = [{"role": "system", "content": system_prompt}, ...]
response = _call_deepseek(messages)
```

## Trace 记录

每次 Agent 执行的每一步都被记录到 `agent_trace_steps` 表：

| 字段 | 说明 |
|------|------|
| `step_type` | think / tool_call / tool_result / answer |
| `tool_name` | 调用的工具名称 |
| `input` | 输入参数 (JSON) |
| `output` | 输出结果 (JSON) |
| `duration_ms` | 执行耗时 |
| `status` | success / failed |

## Evaluation 评测

每次对话结束后自动触发异步评测：

```
finish_trace()
  → async_evaluate_trace.delay()
    → evaluate_agent_trace(trace_id, user_id)
      → 读取 trace 数据
        → 构建评测 prompt
          → DeepSeek 评分 (1-10)
            → 保存到 agent_evaluations 表
```

评测维度：准确性 / 相关性 / 安全性 / 工具使用合理性

## Workflow 编排

支持预设的多 Agent 工作流：

```python
# workflow_service.py
workflows = {
    "research": [ResearchAgent → Summarize],
    "risk": [RiskAgent → Validate → Report],
    "advisor": [PlanAgent → ExecuteAgent → ReviewAgent],
    "compliance": [CheckAgent → AuditAgent → ReportAgent],
}
```
