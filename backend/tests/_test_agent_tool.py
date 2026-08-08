# -*- coding: utf-8 -*-
"""Phase 10-1: Agent Tool Calling 测试"""
import sys
import os

# 确保 backend 在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.agent_service import agent_loop

OK = FAIL = 0


def check(label, ok, detail=""):
    global OK, FAIL
    mark = "PASS" if ok else "FAIL"
    print(f"  {mark}: {label}")
    if detail:
        print(f"    → {detail}")
    if ok:
        OK += 1
    else:
        FAIL += 1


# ============================================================
print("=" * 60)
print("[TEST 1] 基金风险分析 → 调用 analyze_risk")
print("=" * 60)

result = agent_loop(user_id=1, query="新能源基金风险如何？")

check("answer present", len(result["answer"]) > 20, f"len={len(result['answer'])}")

tool_calls = result["tool_calls"]
check("tool_calls not empty", len(tool_calls) > 0, f"count={len(tool_calls)}")

risk_called = any(tc["name"] == "analyze_risk" for tc in tool_calls)
check("called analyze_risk", risk_called, f"tools={[tc['name'] for tc in tool_calls]}")

if risk_called:
    risk_tc = next(tc for tc in tool_calls if tc["name"] == "analyze_risk")
    check("analyze_risk args correct", "fund_name" in risk_tc["args"], f"args={risk_tc['args']}")
    check("analyze_risk result found", risk_tc["result"]["found"], f"data keys={list(risk_tc['result'].get('data', {}).keys())}")
    print(f"  => risk level: {risk_tc['result']['data'].get('risk_level', 'N/A')}")

check("usage has tokens", result["usage"].get("total_tokens", 0) > 0)

print(f"  → Q: 新能源基金风险如何？")
print(f"  → A: {result['answer'][:150]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 2] 收益计算 → 调用 calculate_return")
print("=" * 60)

result2 = agent_loop(user_id=1, query="计算本金10万收益8%")

check("answer present", len(result2["answer"]) > 20, f"len={len(result2['answer'])}")

tool_calls2 = result2["tool_calls"]
check("tool_calls not empty", len(tool_calls2) > 0, f"count={len(tool_calls2)}")

calc_called = any(tc["name"] == "calculate_return" for tc in tool_calls2)
check("called calculate_return", calc_called, f"tools={[tc['name'] for tc in tool_calls2]}")

if calc_called:
    calc_tc = next(tc for tc in tool_calls2 if tc["name"] == "calculate_return")
    check("args has principal", "principal" in calc_tc["args"], f"args={calc_tc['args']}")
    cr = calc_tc["result"]
    check("total_return calculated", cr.get("total_return", 0) > 0, f"return={cr.get('total_return')}")
    check("final_amount calculated", cr.get("final_amount", 0) > 0, f"final={cr.get('final_amount')}")
    print(f"  → 本金={cr.get('principal')} 收益率={cr.get('rate')}% 收益={cr.get('total_return')} 终值={cr.get('final_amount')}")

check("usage has tokens", result2["usage"].get("total_tokens", 0) > 0)

print(f"  → Q: 计算本金10万收益8%")
print(f"  → A: {result2['answer'][:150]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 3] 普通聊天 → 不调用工具")
print("=" * 60)

result3 = agent_loop(user_id=1, query="你好，请介绍一下你自己")

check("answer present", len(result3["answer"]) > 10, f"len={len(result3['answer'])}")

tool_calls3 = result3["tool_calls"]
check("no tool_calls", len(tool_calls3) == 0, f"count={len(tool_calls3)}")

check("usage has tokens", result3["usage"].get("total_tokens", 0) > 0)

print(f"  → Q: 你好，请介绍一下你自己")
print(f"  → A: {result3['answer'][:150]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 4] 直接调用工具函数验证（无 AI）")
print("=" * 60)

from app.services.tools import TOOL_REGISTRY

# 验证 fund_tool
r = TOOL_REGISTRY["get_fund_info"](fund_name="债券")
check("fund_tool found bond", r["found"])
if r["found"]:
    check("bond is 债券型", r["data"]["type"] == "债券型", f"type={r['data']['type']}")

# 验证 calculator_tool
r = TOOL_REGISTRY["calculate_return"](principal=100000, rate=8, years=1)
check("100000*8% return=8000", r["total_return"] == 8000.0, f"return={r['total_return']}")

# 验证 risk_tool
r = TOOL_REGISTRY["analyze_risk"](fund_name="债券基金")
check("risk_tool found bond", r["found"])
if r["found"]:
    check("bond is 低风险", "低风险" in r["data"]["risk_level"], f"risk={r['data']['risk_level']}")

# ============================================================
print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
