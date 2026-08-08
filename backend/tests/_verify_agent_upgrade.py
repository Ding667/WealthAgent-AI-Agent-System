# -*- coding: utf-8 -*-
"""WealthAgent Agent能力升级 - 独立验证脚本（无需启动服务端/DB）

通过 mock 掉 DB 相关模块，直接验证工具逻辑和代码结构。
"""
import sys
import os
import types

# ============================================================
# Mock DB-dependent modules BEFORE any app imports
# ============================================================
mock_db = types.ModuleType("app.db.database")
mock_db.SessionLocal = lambda: None
sys.modules["app.db.database"] = mock_db

mock_models = types.ModuleType("app.db.models")
class _Stub: pass
for _name in ["User", "ChatHistory", "PromptTemplate", "Conversation", "Message",
              "Fund", "UsageRecord", "Trace", "TraceStep", "KnowledgeChunk",
              "Document", "Memory", "RiskAssessment"]:
    setattr(mock_models, _name, _Stub)
sys.modules["app.db.models"] = mock_models

mock_vs = types.ModuleType("app.services.vector_service")
mock_vs.similarity_search = lambda **kw: []
mock_vs.rerank_by_diversity = lambda results, **kw: results
sys.modules["app.services.vector_service"] = mock_vs

# Now safe to import
sys.path.insert(0, ".")

OK = FAIL = 0
def check(label, ok):
    global OK, FAIL
    print(f"  {'PASS' if ok else 'FAIL'}: {label}")
    if ok: OK += 1
    else: FAIL += 1

# ============================================================
# 1. 工具系统验证：6个工具
# ============================================================
print("=" * 60)
print("[1] 工具系统验证：6个工具")

from app.services.tools import tool_manager, TOOL_DEFINITIONS
from app.services.tools.risk_analysis_tool import RiskAnalysisTool
from app.services.tools.portfolio_analysis_tool import PortfolioAnalysisTool
from app.services.tools.risk_tool import RiskTool
from app.services.tools.fund_tool import FundTool
from app.services.tools.calculator_tool import CalculatorTool
from app.services.tools.knowledge_tool import KnowledgeTool

tools = [FundTool(), CalculatorTool(), RiskTool(), RiskAnalysisTool(), PortfolioAnalysisTool(), KnowledgeTool()]
tool_names = [t.name for t in tools]
print(f"  工具名: {tool_names}")
check("工具数量=6", len(tools) == 6)
check("risk_analysis 已创建", "risk_analysis" in tool_names)
check("portfolio_analysis 已创建", "portfolio_analysis" in tool_names)
check("knowledge_search 已创建", "knowledge_search" in tool_names)
check("analyze_risk 已创建", "analyze_risk" in tool_names)
check("get_fund_info 已创建", "get_fund_info" in tool_names)
check("calculate_return 已创建", "calculate_return" in tool_names)
check("TOOL_DEFINITIONS 有6个", len(TOOL_DEFINITIONS) == 6)

# OpenAI schema 格式
for t in tools:
    schema = t.to_openai_schema()
    check(f"{t.name} schema type=function", schema.get("type") == "function")
    check(f"{t.name} schema 有 function.name", "name" in schema.get("function", {}))

# ============================================================
# 2. risk_analysis 工具测试
# ============================================================
print("=" * 60)
print("[2] risk_analysis 工具测试")

risk_tool = RiskAnalysisTool()
check("risk_analysis 工具存在", risk_tool is not None)
check("risk_analysis 有 name", hasattr(risk_tool, "name"))
check("risk_analysis 有 description", hasattr(risk_tool, "description"))
check("risk_analysis 有 params", len(risk_tool.params) == 3)

# 测试1: 25岁，5年投资，稳健 → 中风险
result = risk_tool.execute(age=25, investment_period=5, risk_preference="稳健")
check("执行返回 risk_level", "risk_level" in result)
check("执行返回 risk_score", "risk_score" in result)
check("执行返回 suggested_allocation", "suggested_allocation" in result)
check("执行返回 suggestion", "suggestion" in result)
check("25岁5年稳健 → 中风险", result["risk_level"] == "中风险")
print(f"  结果: level={result['risk_level']} score={result['risk_score']}")

# 测试2: 50岁，2年，保守 → 低风险
result2 = risk_tool.execute(age=50, investment_period=2, risk_preference="保守")
check("50岁2年保守 → 低风险", result2["risk_level"] == "低风险")
print(f"  结果: level={result2['risk_level']} score={result2['risk_score']}")

# 测试3: 30岁，20年，积极 → 高风险
result3 = risk_tool.execute(age=30, investment_period=20, risk_preference="积极")
check("30岁20年积极 → 高风险", result3["risk_level"] == "高风险")
print(f"  结果: level={result3['risk_level']} score={result3['risk_score']}")

# 参数校验
result4 = risk_tool.execute(age=0, investment_period=0, risk_preference="")
check("空参数返回 error", "error" in result4)

# OpenAI schema 格式
schema = risk_tool.to_openai_schema()
check("schema 有 function.name", schema["function"]["name"] == "risk_analysis")
check("schema 有 3个参数", len(schema["function"]["parameters"]["properties"]) == 3)
check("schema required 包含 age", "age" in schema["function"]["parameters"]["required"])

# ============================================================
# 3. portfolio_analysis 工具测试
# ============================================================
print("=" * 60)
print("[3] portfolio_analysis 工具测试")

portfolio_tool = PortfolioAnalysisTool()
check("portfolio_analysis 工具存在", portfolio_tool is not None)
check("portfolio_analysis 有 3个参数", len(portfolio_tool.params) == 3)

# 测试1: 60%股票, 30%债券, 10%现金 → 中高风险
result = portfolio_tool.execute(stock_ratio=60, bond_ratio=30, cash_ratio=10)
check("执行返回 risk_level", "risk_level" in result)
check("执行返回 assessment", "assessment" in result)
check("执行返回 suggestions", "suggestions" in result)
check("执行返回 normalized_ratios", "normalized_ratios" in result)
check("60%股票 → 中高风险", result["risk_level"] == "中高风险")
print(f"  结果: level={result['risk_level']} ratios={result['normalized_ratios']}")

# 测试2: 10%股票, 70%债券, 20%现金 → 低风险
result2 = portfolio_tool.execute(stock_ratio=10, bond_ratio=70, cash_ratio=20)
check("10%股票 → 低风险", result2["risk_level"] == "低风险")

# 测试3: 80%股票, 15%债券, 5%现金 → 高风险
result3 = portfolio_tool.execute(stock_ratio=80, bond_ratio=15, cash_ratio=5)
check("80%股票 → 高风险", result3["risk_level"] == "高风险")

# 归一化测试（总和不是100）
result4 = portfolio_tool.execute(stock_ratio=50, bond_ratio=30, cash_ratio=10)
check("非100比例自动归一化", "归一化" in result4.get("note", "") or "100" in result4.get("note", ""))

# schema
schema = portfolio_tool.to_openai_schema()
check("schema name=portfolio_analysis", schema["function"]["name"] == "portfolio_analysis")

# ============================================================
# 4. knowledge_search 工具验证
# ============================================================
print("=" * 60)
print("[4] knowledge_search 工具验证")

knowledge_tool = KnowledgeTool()
check("knowledge_search 工具存在", knowledge_tool is not None)
check("工具名是 knowledge_search", knowledge_tool.name == "knowledge_search")
check("不再是 query_knowledge", knowledge_tool.name != "query_knowledge")

schema = knowledge_tool.to_openai_schema()
check("schema name=knowledge_search", schema["function"]["name"] == "knowledge_search")

# ============================================================
# 5. chat_stream.py 验证：Tool Calling 流程
# ============================================================
print("=" * 60)
print("[5] chat_stream.py: Tool Calling 流程")

with open("app/api/routes/chat_stream.py", "r", encoding="utf-8") as f:
    cs_code = f.read()

check("导入 tool_manager", "from app.services.tools import tool_manager" in cs_code)
check("导入 TOOL_DEFINITIONS", "TOOL_DEFINITIONS" in cs_code)
check("有 _call_deepseek_with_tools 函数", "_call_deepseek_with_tools" in cs_code)
check("有 _execute_tool 函数", "_execute_tool" in cs_code)
check("发送 tool_call SSE 事件", 'event: tool_call' in cs_code or '"tool_call"' in cs_code)
check("发送 agent_status thinking", '"phase": "thinking"' in cs_code)
check("发送 agent_status tool", '"phase": "tool"' in cs_code)
check("有 trace thinking 记录", '"thinking"' in cs_code)
check("有 trace tool 记录", '"tool"' in cs_code)
check("有 _finalize 函数", "_finalize" in cs_code)
check("TOOL_DEFINITIONS 传入 DeepSeek", '"tools": TOOL_DEFINITIONS' in cs_code)

# ============================================================
# 6. Prompt 验证
# ============================================================
print("=" * 60)
print("[6] Agent System Prompt 验证")

from app.services.prompt_service import DEFAULT_PROMPTS

prompt = DEFAULT_PROMPTS["agent_tool"]["system_prompt"]
check("Prompt 含 WealthAgent", "WealthAgent" in prompt)
check("Prompt 含 判断用户需求", "判断用户需求" in prompt)
check("Prompt 含 选择合适工具", "选择合适工具" in prompt)
check("Prompt 含 知识库优先", "知识库" in prompt and "优先" in prompt)
check("Prompt 含 工具结果优先", "工具结果优先" in prompt)
check("Prompt 含 风险提示", "风险提示" in prompt)
check("Prompt 含 knowledge_search", "knowledge_search" in prompt)
check("Prompt 含 risk_analysis", "risk_analysis" in prompt)
check("Prompt 含 portfolio_analysis", "portfolio_analysis" in prompt)

# ============================================================
# 7. 前端 chat.js 验证
# ============================================================
print("=" * 60)
print("[7] 前端 chat.js: tool_call 事件处理")

js_path = os.path.join("..", "frontend", "src", "api", "chat.js")
if os.path.exists(js_path):
    with open(js_path, "r", encoding="utf-8") as f:
        js_code = f.read()
    check("有 onToolCall 回调", "onToolCall" in js_code)
    check("处理 tool_call 事件", "tool_call" in js_code)
    check("注释含 onToolCall", "onToolCall" in js_code)
else:
    print("  SKIP: chat.js 不存在")

# ============================================================
# 8. 前端 ChatView.vue 验证
# ============================================================
print("=" * 60)
print("[8] 前端 ChatView.vue: 工具执行展示")

vue_path = os.path.join("..", "frontend", "src", "views", "ChatView.vue")
if os.path.exists(vue_path):
    with open(vue_path, "r", encoding="utf-8") as f:
        vue_code = f.read()
    check("有 tool-trace 区域", "tool-trace" in vue_code)
    check("有 tool-step 展示", "tool-step" in vue_code)
    check("有 tool-step-name", "tool-step-name" in vue_code)
    check("有 tool-step-args", "tool-step-args" in vue_code)
    check("有 onToolCall 回调", "onToolCall(toolCall)" in vue_code)
    check("有 pendingToolCalls", "pendingToolCalls" in vue_code)
    check("有 toolCalls 消息字段", "toolCalls" in vue_code)
    check("有 thinking 状态颜色", "thinking" in vue_code)
    check("CSS .tool-step 样式", ".tool-step" in vue_code)
else:
    print("  SKIP: ChatView.vue 不存在")

# ============================================================
# 9. 新增工具文件验证
# ============================================================
print("=" * 60)
print("[9] 新增工具文件验证")

check("risk_analysis_tool.py 存在", os.path.exists("app/services/tools/risk_analysis_tool.py"))
check("portfolio_analysis_tool.py 存在", os.path.exists("app/services/tools/portfolio_analysis_tool.py"))

# __init__.py 注册验证
with open("app/services/tools/__init__.py", "r", encoding="utf-8") as f:
    init_code = f.read()
check("__init__.py 导入 RiskAnalysisTool", "RiskAnalysisTool" in init_code)
check("__init__.py 导入 PortfolioAnalysisTool", "PortfolioAnalysisTool" in init_code)
check("__init__.py 注册 RiskAnalysisTool", "register(RiskAnalysisTool" in init_code)
check("__init__.py 注册 PortfolioAnalysisTool", "register(PortfolioAnalysisTool" in init_code)

# ============================================================
# 10. Trace 记录验证
# ============================================================
print("=" * 60)
print("[10] Trace 记录验证")

check("chat_stream 有 create_trace", "create_trace" in cs_code)
check("chat_stream 有 add_trace_step", "add_trace_step" in cs_code)
check("chat_stream 有 finish_trace", "finish_trace" in cs_code)
check("Trace 记录 thinking 步骤", 'add_trace_step(trace_id, "thinking"' in cs_code)
check("Trace 记录 tool 步骤", 'add_trace_step(trace_id, "tool"' in cs_code)
check("Trace 记录 generation 步骤", 'add_trace_step(tid, "generation"' in cs_code)
check("Trace 记录 rag 步骤", 'add_trace_step(trace_id, "rag"' in cs_code)

# ============================================================
# 结果
# ============================================================
print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
sys.exit(0 if FAIL == 0 else 1)
