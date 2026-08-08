# -*- coding: utf-8 -*-
"""Phase 10-6: Agent Observability 运行轨迹记录系统 测试"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

OK = FAIL = 0


def safe(msg):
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
safe("[SETUP] 导入服务 & 工具")
safe("=" * 60)

from app.services.trace_service import (
    create_trace, add_trace_step, finish_trace, get_trace, get_user_traces,
)
from app.services.agent_service import agent_reflection_loop

check("create_trace 可导入", callable(create_trace))
check("add_trace_step 可导入", callable(add_trace_step))
check("finish_trace 可导入", callable(finish_trace))
check("get_trace 可导入", callable(get_trace))
check("get_user_traces 可导入", callable(get_user_traces))
check("agent_reflection_loop 可导入", callable(agent_reflection_loop))

# ---- 为隔离测试创建用户 ----
from app.db.database import SessionLocal
from app.db.models import User
safe("")
safe("--- [SETUP] 创建测试用户 user_trace_a / user_trace_b ---")
db = SessionLocal()
try:
    for uname in ["trace_777", "trace_888", "trace_99"]:
        existing = db.query(User).filter(User.username == uname).first()
        if not existing:
            db.add(User(username=uname, password_hash="test"))
    db.commit()
    ua = db.query(User).filter(User.username == "trace_777").first()
    ub = db.query(User).filter(User.username == "trace_888").first()
    ut = db.query(User).filter(User.username == "trace_99").first()
    uid_a = ua.id if ua else 777
    uid_b = ub.id if ub else 888
    uid_t = ut.id if ut else 99
    check("创建测试用户成功", ua is not None and ub is not None,
          f"a={ua.id if ua else '?'}, b={ub.id if ub else '?'}")
finally:
    db.close()


safe(f"  -> uid_a={uid_a}, uid_b={uid_b}, uid_t={uid_t}")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 1] Agent 复杂任务 — trace 完整记录")
safe("=" * 60)

query1 = "帮我分析新能源基金的风险"
result1 = agent_reflection_loop(user_id=1, query=query1)

check("返回 answer", len(result1.get("answer", "")) > 20)
check("返回 trace_id", result1.get("trace_id") is not None,
      f"trace_id={result1.get('trace_id')}")
check("mode is reflection", result1.get("mode") == "reflection")

# 查询完整 trace
trace_id = result1["trace_id"]
if trace_id:
    detail = get_trace(trace_id, user_id=1)
    check("get_trace 返回结果", detail is not None)

    if detail:
        steps = detail.get("steps", [])
        step_types = [s["type"] for s in steps]

        safe(f"  -> 共 {len(steps)} 个步骤: {step_types}")

        check("包含 planner 步骤", "planner" in step_types)
        check("包含 tool 步骤", "tool" in step_types)
        check("包含 generation 步骤", "generation" in step_types)
        check("包含 reflection 步骤", "reflection" in step_types)
        check("包含 memory 步骤", "memory" in step_types)
        check("包含 rag 步骤", "rag" in step_types)

        # 验证 status 是 success
        check("trace status=success", detail.get("status") == "success",
              f"status={detail.get('status')}")

        # 验证 query 正确
        check("trace query 匹配", query1 in detail.get("query", ""))
else:
    check("trace_id 存在", False, "trace_id is None")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 2] Tool 步骤详细记录 — 每个工具都有 trace")
safe("=" * 60)

query2 = "查询新能源基金信息并分析风险"
result2 = agent_reflection_loop(user_id=1, query=query2)
trace_id2 = result2.get("trace_id")

if trace_id2:
    detail2 = get_trace(trace_id2, user_id=1)
    if detail2:
        tool_steps = [s for s in detail2["steps"] if s["type"] == "tool"]
        check("至少 2 个 tool 步骤", len(tool_steps) >= 2,
              f"count={len(tool_steps)}")

        # 验证每个 tool 步骤有 name
        all_have_name = all(s.get("name") for s in tool_steps)
        check("每个 tool 步骤有 step_name", all_have_name,
              f"names={[s.get('name') for s in tool_steps]}")

        # 验证包含 get_fund_info 和 analyze_risk
        tool_names = [s["name"] for s in tool_steps]
        check("包含 get_fund_info", "get_fund_info" in tool_names)
        check("包含 analyze_risk", "analyze_risk" in tool_names)

        safe(f"  -> tool steps: {tool_names}")
else:
    check("trace_id 存在", False, "trace_id is None")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 3] Reflection 记录 — score / approved 保存")
safe("=" * 60)

query3 = "新能源基金风险如何"
result3 = agent_reflection_loop(user_id=1, query=query3)
trace_id3 = result3.get("trace_id")

if trace_id3:
    detail3 = get_trace(trace_id3, user_id=1)
    if detail3:
        ref_steps = [s for s in detail3["steps"] if s["type"] == "reflection"]
        check("有 reflection 步骤", len(ref_steps) >= 1)

        if ref_steps:
            ref_output = ref_steps[0].get("output", {})
            if isinstance(ref_output, dict):
                check("reflection 有 score", "score" in ref_output,
                      f"score={ref_output.get('score')}")
                check("reflection 有 approved", "approved" in ref_output,
                      f"approved={ref_output.get('approved')}")
                check("reflection score >= 0",
                      ref_output.get("score", -1) >= 0)
            safe(f"  -> reflection: score={ref_output.get('score')}, "
                 f"approved={ref_output.get('approved')}")
else:
    check("trace_id 存在", False, "trace_id is None")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 4] 用户隔离 — user_a trace 不能被 user_b 访问")
safe("=" * 60)

# 用 uid_a 创建 trace
result_a = agent_reflection_loop(user_id=uid_a, query="新能源基金风险")
trace_a = result_a.get("trace_id")

if trace_a:
    # uid_a 可以访问
    detail_owner = get_trace(trace_a, user_id=uid_a)
    check("owner 可访问自己的 trace", detail_owner is not None)

    # uid_b 不能访问
    detail_other = get_trace(trace_a, user_id=uid_b)
    check("其他用户不能访问", detail_other is None)

    # get_user_traces 也隔离
    traces_owner = get_user_traces(user_id=uid_a, limit=20)
    traces_other = get_user_traces(user_id=uid_b, limit=20)
    owner_ids = [t["trace_id"] for t in (traces_owner or [])]
    other_ids = [t["trace_id"] for t in (traces_other or [])]
    check("owner 列表包含自己的 trace", trace_a in owner_ids)
    if traces_other is None:
        traces_other = []
    check("other 列表不包含别人的 trace", trace_a not in other_ids)
else:
    check("trace_id 存在", False, "trace_id is None")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 5] 简单聊天 — direct 模式也有 trace")
safe("=" * 60)

result5 = agent_reflection_loop(user_id=1, query="你好")
check("mode is direct", result5.get("mode") == "direct")
check("direct 模式也有 trace_id",
      result5.get("trace_id") is not None,
      f"trace_id={result5.get('trace_id')}")

trace_id5 = result5.get("trace_id")
if trace_id5:
    detail5 = get_trace(trace_id5, user_id=1)
    check("direct trace 可查询", detail5 is not None)
    if detail5:
        check("direct trace status=success",
              detail5.get("status") == "success")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 6] 性能 — duration_ms 存在")
safe("=" * 60)

query6 = "新能源基金风险分析"
result6 = agent_reflection_loop(user_id=1, query=query6)
trace_id6 = result6.get("trace_id")

if trace_id6:
    detail6 = get_trace(trace_id6, user_id=1)
    if detail6:
        steps = detail6["steps"]
        # 检查至少有些步骤有 duration_ms
        has_duration = any(s.get("duration_ms") for s in steps)
        check("部分步骤有 duration_ms", has_duration,
              f"steps_with_duration={sum(1 for s in steps if s.get('duration_ms'))}")

        # 打印耗时统计
        durations = [(s["type"], s.get("duration_ms")) for s in steps
                     if s.get("duration_ms")]
        if durations:
            safe(f"  -> durations: {durations[:6]}")
else:
    check("trace_id 存在", False, "trace_id is None")

# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 7] trace_service 基础操作")
safe("=" * 60)

# 手动创建 → 加步骤 → 完成 → 查询 的完整流程
tid = create_trace(user_id=uid_t, query="测试查询", mode="reflection")
check("create_trace 返回 int", isinstance(tid, int) and tid > 0,
      f"trace_id={tid}")

if tid:
    sid1 = add_trace_step(tid, "planner",
                          output_data={"steps": 2, "plan": [{"step": 1}]})
    check("add_trace_step 返回 int", isinstance(sid1, int) and sid1 > 0)

    sid2 = add_trace_step(tid, "tool", step_name="get_fund_info",
                          input_data={"fund_name": "test"},
                          output_data={"found": True},
                          duration_ms=150)
    check("add_trace_step with name/duration", isinstance(sid2, int) and sid2 > 0)

    finish_trace(tid, total_tokens=500)
    check("finish_trace 成功", True)  # 不抛异常即成功

    detail = get_trace(tid, user_id=uid_t)
    check("get_trace 返回完整数据", detail is not None and len(detail["steps"]) == 2,
          f"steps={len(detail['steps']) if detail else 0}")

    # 验证 total_tokens
    check("total_tokens 保存正确",
          detail and detail.get("total_tokens") == 500,
          f"tokens={detail.get('total_tokens') if detail else 'N/A'}")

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
