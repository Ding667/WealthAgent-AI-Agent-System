# -*- coding: utf-8 -*-
"""Phase 10-4: Agent Planning 多步骤任务规划系统 测试"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

OK = FAIL = 0


def safe(msg):
    """Safe print on Windows console (handle GBK-incompatible chars)."""
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode('ascii', errors='replace').decode('ascii'))


def check(label, ok, detail=""):
    global OK, FAIL
    mark = "PASS" if ok else "FAIL"
    safe(f"  {mark}: {label}")
    if detail:
        safe(f"    -> {detail}")
    if ok:
        OK += 1
    else:
        FAIL += 1


# ============================================================
safe("=" * 60)
safe("[SETUP] 导入服务模块 & 工具管理器")
safe("=" * 60)

from app.services.planner_service import plan_task, _build_tools_description, _parse_plan
from app.services.tools import tool_manager
from app.services.agent_service import agent_plan_loop

names = tool_manager.list_names()
check("ToolManager 已注册 3 个工具", len(names) == 3, f"tools={names}")
check("get_fund_info in tool_manager", "get_fund_info" in names)
check("analyze_risk in tool_manager", "analyze_risk" in names)
check("calculate_return in tool_manager", "calculate_return" in names)

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 1] 复杂任务 — Planner 生成多步骤计划")
safe("=" * 60)

query = "分析新能源基金风险，并计算投入10万元5年的收益"
plan = plan_task(query)

check("planner returned list", isinstance(plan, list))
check("plan has steps", len(plan) >= 2, f"steps={len(plan)}")
safe(f"  -> 生成 {len(plan)} 个步骤:")

actions_found = set()
for s in plan:
    safe(f"     step {s['step']}: {s['action']}({s['args']})")
    actions_found.add(s["action"])

expected = {"get_fund_info", "analyze_risk", "calculate_return"}
overlap = actions_found & expected
check("计划包含至少 2 种工具", len(overlap) >= 2, f"found={overlap}")
check("analyze_risk 在计划中", "analyze_risk" in actions_found)
check("calculate_return 在计划中", "calculate_return" in actions_found)

calc_steps = [s for s in plan if s["action"] == "calculate_return"]
risk_steps = [s for s in plan if s["action"] == "analyze_risk"]
if calc_steps and risk_steps:
    calc_max_step = max(s["step"] for s in calc_steps)
    risk_max_step = max(s["step"] for s in risk_steps)
    check("calculate_return 在 analyze_risk 之后或同位置",
          calc_max_step >= risk_max_step,
          f"calc_step={calc_max_step} risk_step={risk_max_step}")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 2] 简单任务 — 不生成计划，直接回答")
safe("=" * 60)

simple_queries = ["你好", "今天天气怎么样", "什么是基金"]
for q in simple_queries:
    plan = plan_task(q)
    is_empty = len(plan) == 0
    check(f"简单问题「{q}」→ plan 为空", is_empty, f"steps={len(plan)}")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 3] 复杂任务 — agent_plan_loop 端到端执行")
safe("=" * 60)

query3 = "帮我查一下新能源基金的信息，然后分析它的风险"
result = agent_plan_loop(user_id=1, query=query3)

check("返回 answer", len(result.get("answer", "")) > 10,
      f"len={len(result.get('answer', ''))}")
check("有 plan", len(result.get("plan", [])) >= 1,
      f"plan_steps={len(result.get('plan', []))}")
check("有 step_results", len(result.get("step_results", [])) >= 1,
      f"results={len(result.get('step_results', []))}")
check("mode is planning", result.get("mode") == "planning",
      f"mode={result.get('mode')}")

for sr in result.get("step_results", []):
    has_error = "error" in sr.get("result", {})
    check(f"步骤 {sr['step']} ({sr['action']}) 执行成功",
          not has_error,
          f"result_keys={list(sr.get('result', {}).keys())[:3]}")

safe("")
safe("  --- 最终回答摘要 ---")
safe(f"  {result['answer'][:200]}...")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 4] 简单任务 — agent_plan_loop 回退到 direct 模式")
safe("=" * 60)

query4 = "你好，请介绍一下你自己"
result4 = agent_plan_loop(user_id=1, query=query4)

check("返回 answer", len(result4.get("answer", "")) > 5)
check("mode is direct", result4.get("mode") == "direct",
      f"mode={result4.get('mode')}")
check("plan is empty", result4.get("plan") == [])
check("step_results is empty", result4.get("step_results") == [])
safe(f"  -> answer: {result4['answer'][:120]}...")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 5] 工具失败恢复 — 模拟工具异常")
safe("=" * 60)

from app.services.tools.base_tool import BaseTool, ToolParam


class FailingTool(BaseTool):
    @property
    def name(self) -> str:
        return "failing_tool"

    @property
    def description(self) -> str:
        return "一个会失败的测试工具"

    @property
    def params(self) -> list[ToolParam]:
        return [ToolParam("input", "string", "输入", required=True)]

    def execute(self, input: str = "") -> dict:
        raise RuntimeError("模拟工具崩溃: 网络超时")


tool_manager.register(FailingTool())
check("注册 failing_tool 成功", "failing_tool" in tool_manager.list_names())

fake_plan = [
    {"step": 1, "action": "get_fund_info", "args": {"fund_name": "新能源基金"}},
    {"step": 2, "action": "failing_tool", "args": {"input": "test"}},
]
for step in fake_plan:
    result = tool_manager.execute(step["action"], **step["args"])
    if step["action"] == "failing_tool":
        check(f"步骤 {step['step']} ({step['action']}) 返回 error 而非崩溃",
              "error" in result, f"result={result}")
    else:
        check(f"步骤 {step['step']} ({step['action']}) 正常执行",
              "error" not in str(result)[:50], f"ok")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 6] 用户隔离 — Memory / RAG 不混淆")
safe("=" * 60)

query6 = "分析新能源基金风险"
result_u1 = agent_plan_loop(user_id=999901, query=query6)
result_u2 = agent_plan_loop(user_id=999902, query=query6)

check("user1 返回 answer", len(result_u1.get("answer", "")) > 5)
check("user2 返回 answer", len(result_u2.get("answer", "")) > 5)

sr1 = result_u1.get("step_results", [])
sr2 = result_u2.get("step_results", [])
check("user1 工具结果非空", len(sr1) >= 1)
check("user2 工具结果非空", len(sr2) >= 1)

safe(f"  -> user1 步骤数: {len(sr1)}, user2 步骤数: {len(sr2)}")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 7] Planner JSON 解析 — 边界情况")
safe("=" * 60)

raw1 = '[{"step":1,"action":"get_fund_info","args":{"fund_name":"test"}}]'
plan1 = _parse_plan(raw1)
check("纯 JSON 解析成功", plan1 is not None and len(plan1) == 1)

raw2 = '```json\n[{"step":1,"action":"get_fund_info","args":{"fund_name":"test"}}]\n```'
plan2 = _parse_plan(raw2)
check("```json 包裹解析成功", plan2 is not None and len(plan2) == 1)

raw3 = '```\n[{"step":1,"action":"get_fund_info","args":{"fund_name":"test"}}]\n```'
plan3 = _parse_plan(raw3)
check("``` 包裹解析成功", plan3 is not None and len(plan3) == 1)

raw4 = '[]'
plan4 = _parse_plan(raw4)
check("空数组解析成功", plan4 is not None and len(plan4) == 0)

raw5 = '这不是 JSON'
plan5 = _parse_plan(raw5)
check("无效 JSON 返回 None", plan5 is None)

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 8] ToolManager — 注册/查询/执行/向后兼容")
safe("=" * 60)

from app.services.tools import tool_manager as tm

fund = tm.get_tool("get_fund_info")
check("get_tool 返回 FundTool", fund is not None, f"type={type(fund).__name__}")

all_tools = tm.list_tools()
check("list_tools 包含 4 个工具（含 failing_tool）",
      len(all_tools) == 4, f"count={len(all_tools)}")

check("FundTool 有 name 属性", fund.name == "get_fund_info")
check("FundTool 有 description", len(fund.description) > 5)
check("FundTool 有 params", len(fund.params) == 2,
      f"param_names={[p.name for p in fund.params]}")
check("FundTool.to_openai_schema 返回 dict",
      "type" in fund.to_openai_schema() and "function" in fund.to_openai_schema())
check("FundTool.to_planner_schema 返回 dict",
      "action" in fund.to_planner_schema() and "description" in fund.to_planner_schema())

from app.services.tools import TOOL_REGISTRY, TOOL_DEFINITIONS
check("TOOL_REGISTRY 存在（向后兼容）",
      isinstance(TOOL_REGISTRY, dict) and len(TOOL_REGISTRY) >= 3,
      f"count={len(TOOL_REGISTRY)}")
check("TOOL_DEFINITIONS 存在（向后兼容）",
      isinstance(TOOL_DEFINITIONS, list) and len(TOOL_DEFINITIONS) >= 3,
      f"count={len(TOOL_DEFINITIONS)}")

# ============================================================
safe("")
safe("=" * 60)
safe("[SUMMARY] 测试完成")
safe("=" * 60)
safe(f"  PASS: {OK} / {OK + FAIL}")
if FAIL:
    safe(f"  FAIL: {FAIL}")
    sys.exit(1)
else:
    safe("  ALL TESTS PASSED!")
    sys.exit(0)
