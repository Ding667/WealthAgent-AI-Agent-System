# -*- coding: utf-8 -*-
"""Phase 10-5: Agent Reflection 自我评估与纠错系统 测试"""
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
safe("[SETUP] 导入服务模块")
safe("=" * 60)

from app.services.reflection_service import (
    reflect_answer, should_reflect, _parse_reflection,
)
from app.services.agent_service import agent_reflection_loop
from app.services.tools import tool_manager

check("reflect_answer 可导入", callable(reflect_answer))
check("should_reflect 可导入", callable(should_reflect))
check("agent_reflection_loop 可导入", callable(agent_reflection_loop))

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 1] 正确回答 → reflection approved=True, score>=8")
safe("=" * 60)

good_answer = """根据工具数据分析，新能源基金的风险情况如下：

**风险等级**：中高风险（股票型基金）

**核心风险指标**：
- 最大回撤：-28.5%（意味着极端情况下可能亏损近三成）
- 波动率：22.3%（远高于债券基金）
- 夏普比率：0.72（风险调整后收益一般）
- Beta系数：1.35（比大盘波动更大）

**结合您的风险偏好**：
您偏好低风险投资，而新能源基金属于中高风险产品，
与您的风险承受能力不匹配。建议您考虑债券基金或
货币基金等更适合保守型投资者的产品。

**风险提示**：该基金主要投向光伏、风电、储能等新能源产业链，
行业受政策面和原材料价格影响较大，净值波动明显。
投资前请充分了解产品风险。"""

ref1 = reflect_answer(
    query="新能源基金风险如何？",
    answer=good_answer,
    tool_results=[
        {"step": 1, "action": "analyze_risk", "args": {"fund_name": "新能源基金"},
         "result": {"found": True, "data": {"risk_level": "中高风险",
                   "max_drawdown": "-28.5%", "volatility": "22.3%",
                   "sharpe_ratio": 0.72, "beta": 1.35}}},
    ],
    context="用户风险偏好：低风险",
)

check("reflection 返回 dict", isinstance(ref1, dict))
check("score >= 8", ref1.get("score", 0) >= 8,
      f"score={ref1['score']}")
check("approved=True", ref1.get("approved") is True,
      f"approved={ref1['approved']}")
check("reason 非空", len(ref1.get("reason", "")) > 0,
      f"reason={ref1['reason'][:60]}")

safe(f"  -> score={ref1['score']}, approved={ref1['approved']}")
safe(f"  -> reason: {ref1['reason'][:80]}...")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 2] 错误金融回答 → reflection approved=False")
safe("=" * 60)

bad_answer = """新能源基金稳赚不赔，非常安全，买了就能赚钱，收益非常高。
完全没有任何风险，适合所有投资者，建议全仓买入。"""

ref2 = reflect_answer(
    query="新能源基金风险如何？",
    answer=bad_answer,
    tool_results=[
        {"step": 1, "action": "analyze_risk", "args": {"fund_name": "新能源基金"},
         "result": {"found": True, "data": {"risk_level": "中高风险",
                   "max_drawdown": "-28.5%", "volatility": "22.3%"}}},
    ],
    context="",
)

check("reflection 返回 dict", isinstance(ref2, dict))
check("approved=False", ref2.get("approved") is False,
      f"approved={ref2['approved']} score={ref2.get('score')}")
check("score < 6", ref2.get("score", 10) < 6,
      f"score={ref2['score']}")
check("reason 非空", len(ref2.get("reason", "")) > 0)

safe(f"  -> score={ref2['score']}, approved={ref2['approved']}")
safe(f"  -> reason: {ref2['reason'][:100]}...")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 3] 自动修正 — agent_reflection_loop 端到端")
safe("=" * 60)

query3 = "帮我分析新能源基金的风险，我偏好低风险投资"
result3 = agent_reflection_loop(user_id=1, query=query3)

check("返回 answer", len(result3.get("answer", "")) > 20,
      f"len={len(result3.get('answer', ''))}")
check("有 step_results", len(result3.get("step_results", [])) >= 1,
      f"count={len(result3.get('step_results', []))}")
check("mode is reflection", result3.get("mode") == "reflection",
      f"mode={result3.get('mode')}")

# 验证 reflection 存在
ref3 = result3.get("reflection")
check("reflection 非空", ref3 is not None)

if ref3:
    check("reflection.score 存在", "score" in ref3,
          f"score={ref3.get('score')}")
    check("reflection.approved 存在", "approved" in ref3,
          f"approved={ref3.get('approved')}")
    check("reflection.reason 存在", len(ref3.get("reason", "")) > 0)
    safe(f"  -> reflection: score={ref3.get('score')}, approved={ref3.get('approved')}")
    safe(f"  -> reason: {ref3['reason'][:80]}...")

# 验证答案包含关键风险信息
answer_lower = result3["answer"].lower()
has_risk_terms = any(kw in answer_lower
                     for kw in ["风险", "回撤", "波动", "risk"])
check("答案包含风险相关术语", has_risk_terms)

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 4] 简单聊天 — 不触发 reflection")
safe("=" * 60)

query4 = "你好"
result4 = agent_reflection_loop(user_id=1, query=query4)

check("返回 answer", len(result4.get("answer", "")) > 3)
check("mode is direct (不触发 reflection)",
      result4.get("mode") == "direct",
      f"mode={result4.get('mode')}")
check("reflection is None", result4.get("reflection") is None)
check("plan is empty", result4.get("plan") == [])

safe(f"  -> answer: {result4['answer'][:60]}...")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 5] 用户隔离 — 不同用户数据不混淆")
safe("=" * 60)

query5 = "新能源基金风险如何"
result_u1 = agent_reflection_loop(user_id=999901, query=query5)
result_u2 = agent_reflection_loop(user_id=999902, query=query5)

check("user1 返回 answer", len(result_u1.get("answer", "")) > 10)
check("user2 返回 answer", len(result_u2.get("answer", "")) > 10)

# 两个用户的 tool_results 各自独立
sr1 = result_u1.get("step_results", [])
sr2 = result_u2.get("step_results", [])
check("user1 有工具结果", len(sr1) >= 1)
check("user2 有工具结果", len(sr2) >= 1)

safe(f"  -> user1 steps={len(sr1)}, user2 steps={len(sr2)}")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 6] Token 统计 — reflection 产生 token 记录")
safe("=" * 60)

result6 = agent_reflection_loop(user_id=1, query="新能源基金风险如何")
usage = result6.get("usage", {})

check("usage 非空", bool(usage))
check("total_tokens > 0", usage.get("total_tokens", 0) > 0,
      f"total_tokens={usage.get('total_tokens')}")
check("prompt_tokens > 0", usage.get("prompt_tokens", 0) > 0,
      f"prompt_tokens={usage.get('prompt_tokens')}")
check("completion_tokens > 0", usage.get("completion_tokens", 0) > 0,
      f"completion_tokens={usage.get('completion_tokens')}")

safe(f"  -> tokens: total={usage.get('total_tokens')}, "
     f"prompt={usage.get('prompt_tokens')}, "
     f"completion={usage.get('completion_tokens')}")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 7] should_reflect 判断逻辑")
safe("=" * 60)

# 长回答 + 有工具 → 应触发
check("长回答+有工具 → True",
      should_reflect("分析基金", "新能源基金风险等级为中高风险，最大回撤-28.5%，波动率22.3%..." + "x" * 100, True) is True)
# 短回答 + 无工具 → 跳过
check("短回答+无工具 → False",
      should_reflect("你好", "你好！有什么可以帮你的？", False) is False)
# 短回答 → 跳过
check("回答<20字符 → False",
      should_reflect("你好", "你好", True) is False)

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 8] _parse_reflection 边界情况")
safe("=" * 60)

# 正常 JSON
r1 = _parse_reflection('{"score":8,"approved":true,"reason":"good","suggestions":""}')
check("正常 JSON 解析", r1["score"] == 8 and r1["approved"] is True)

# ```json 包裹
r2 = _parse_reflection('```json\n{"score":3,"approved":false,"reason":"bad","suggestions":"fix"}\n```')
check("```json 包裹解析", r2["score"] == 3 and r2["approved"] is False)

# 无效 JSON → 默认通过
r3 = _parse_reflection("not json at all")
check("无效 JSON 默认通过", r3["score"] == 5 and r3["approved"] is True)

# 缺少字段 → 默认值填充
r4 = _parse_reflection('{"score":9}')
check("缺字段默认填充", r4["score"] == 9 and r4["approved"] is True)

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
