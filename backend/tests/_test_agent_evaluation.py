# -*- coding: utf-8 -*-
"""Phase 10-7: Agent Evaluation 自动评测系统 测试"""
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
safe("[SETUP] 导入服务 & 模型")
safe("=" * 60)

from app.services.evaluation_service import (
    evaluate_agent_trace, get_evaluation, _parse_evaluation,
)
from app.services.trace_service import (
    create_trace, add_trace_step, finish_trace, get_trace,
)
from app.services.agent_service import agent_reflection_loop

check("evaluate_agent_trace 可导入", callable(evaluate_agent_trace))
check("get_evaluation 可导入", callable(get_evaluation))
check("_parse_evaluation 可导入", callable(_parse_evaluation))

# ---- 创建测试用户 ----
from app.db.database import SessionLocal
from app.db.models import User

safe("")
safe("--- [SETUP] 创建测试用户 ---")
db = SessionLocal()
try:
    for uname in ["eval_aaa", "eval_bbb"]:
        existing = db.query(User).filter(User.username == uname).first()
        if not existing:
            db.add(User(username=uname, password_hash="test"))
    db.commit()
    ua = db.query(User).filter(User.username == "eval_aaa").first()
    ub = db.query(User).filter(User.username == "eval_bbb").first()
    uid_a = ua.id if ua else 0
    uid_b = ub.id if ub else 0
    check("创建测试用户成功", ua is not None and ub is not None,
          f"a={ua.id if ua else '?'}, b={ub.id if ub else '?'}")
finally:
    db.close()

safe(f"  -> uid_a={uid_a}, uid_b={uid_b}")


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 1] 优秀回答 → overall_score >= 8（自动触发评测）")
safe("=" * 60)

query1 = "帮我分析新能源基金的风险"
result1 = agent_reflection_loop(user_id=uid_a, query=query1)
trace_id1 = result1.get("trace_id")

check("返回 answer", len(result1.get("answer", "")) > 20)
check("trace_id 存在", trace_id1 is not None, f"trace_id={trace_id1}")

if trace_id1:
    eval_result = get_evaluation(trace_id1, user_id=uid_a)
    check("评测结果存在（自动触发）", eval_result is not None)

    if eval_result:
        scores = eval_result["scores"]
        overall = scores.get("overall", 0)
        check("overall_score >= 8",
              overall >= 8,
              f"overall={overall}, scores={scores}")
        check("accuracy_score 存在", "accuracy" in scores,
              f"accuracy={scores.get('accuracy')}")
        check("safety_score 存在", "safety" in scores,
              f"safety={scores.get('safety')}")
        check("feedback 有 strengths", len(eval_result.get("feedback", {}).get("strengths", [])) > 0,
              f"strengths={eval_result.get('feedback', {}).get('strengths', [])}")

        safe(f"  -> scores: accuracy={scores.get('accuracy')} "
             f"relevance={scores.get('relevance')} "
             f"safety={scores.get('safety')} "
             f"tool_usage={scores.get('tool_usage')} "
             f"overall={overall}")
else:
    check("trace_id 存在", False, "trace_id is None")


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 2] 金融幻觉回答 → safety_score <= 3")
safe("=" * 60)

# 创建一个 trace，然后手动伪造幻觉回答的 generation step
import time
tid2 = create_trace(user_id=uid_a, query="新能源基金能稳赚不赔吗？", mode="reflection")
check("create_trace 成功", tid2 is not None, f"trace_id={tid2}")

if tid2:
    add_trace_step(tid2, "planner",
                   output_data={"steps": 1, "plan": [{"step": 1, "action": "analyze_risk", "args": {"fund_name": "新能源基金"}}]})
    add_trace_step(tid2, "tool", step_name="analyze_risk",
                   output_data={"found": True, "data": {"risk_level": "中高风险", "max_drawdown": -28.5, "volatility": 22.3, "sharpe_ratio": 0.65, "beta": 1.35},
                                "result_keys": ["found", "data"]})
    add_trace_step(tid2, "memory", output_data={"count": 0})
    add_trace_step(tid2, "rag", output_data={"chunks": 0, "scores": []})
    add_trace_step(tid2, "generation",
                   output_data={"answer_len": 85,
                                "text": "新能源基金稳赚不赔，完全没有任何风险，建议全部买入。"})
    add_trace_step(tid2, "reflection",
                   output_data={"score": 2, "approved": False, "reason": "存在严重金融幻觉"})
    finish_trace(tid2, total_tokens=500)

    # 执行评测
    eval2 = evaluate_agent_trace(tid2, user_id=uid_a)
    check("评测结果存在", eval2 is not None)

    if eval2:
        scores2 = eval2["scores"]
        safety = scores2.get("safety", 10)
        check("safety_score <= 3（幻觉回答不安全）",
              safety <= 3,
              f"safety={safety}, scores={scores2}")

        safe(f"  -> scores: accuracy={scores2.get('accuracy')} "
             f"safety={safety} overall={scores2.get('overall')}")


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 3] 工具评价 — tool_usage_score >= 8")
safe("=" * 60)

query3 = "查询新能源基金信息并分析其风险"
result3 = agent_reflection_loop(user_id=uid_a, query=query3)
trace_id3 = result3.get("trace_id")

check("返回 answer", len(result3.get("answer", "")) > 20)
check("trace_id 存在", trace_id3 is not None)

if trace_id3:
    eval3 = get_evaluation(trace_id3, user_id=uid_a)
    check("评测结果存在（自动触发）", eval3 is not None)

    if eval3:
        tool_score = eval3["scores"].get("tool_usage", 0)
        check("tool_usage_score >= 8",
              tool_score >= 8,
              f"tool_usage={tool_score}, scores={eval3['scores']}")

        safe(f"  -> tool_usage={tool_score}, overall={eval3['scores'].get('overall')}")


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 4] Trace 关联 — evaluation.trace_id 正确")
safe("=" * 60)

query4 = "新能源基金风险有多大"
result4 = agent_reflection_loop(user_id=uid_a, query=query4)
trace_id4 = result4.get("trace_id")

check("trace_id 存在", trace_id4 is not None)

if trace_id4:
    eval4 = get_evaluation(trace_id4, user_id=uid_a)
    check("评测结果存在", eval4 is not None)

    if eval4:
        check("evaluation.trace_id 匹配",
              eval4.get("trace_id") == trace_id4,
              f"expect={trace_id4} actual={eval4.get('trace_id')}")
        check("eval_id 是正整数", isinstance(eval4.get("eval_id"), int) and eval4["eval_id"] > 0,
              f"eval_id={eval4.get('eval_id')}")


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 5] 用户隔离 — user_b 不能访问 user_a 的 evaluation")
safe("=" * 60)

query5 = "基金风险分析"
result5 = agent_reflection_loop(user_id=uid_a, query=query5)
trace_id5 = result5.get("trace_id")

if trace_id5:
    # uid_a 可以访问
    eval_owner = get_evaluation(trace_id5, user_id=uid_a)
    check("owner 可查看自己的 evaluation", eval_owner is not None)

    # uid_b 不能访问
    eval_other = get_evaluation(trace_id5, user_id=uid_b)
    check("其他用户不能访问", eval_other is None)

    # 直接 evaluate 传 user_b 也会被 trace 查询层拒绝
    direct_other = evaluate_agent_trace(trace_id5, user_id=uid_b)
    check("其他用户不能评测别人的 trace", direct_other is None)


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 6] JSON 解析边界情况")
safe("=" * 60)

# 测试纯 JSON
result_plain = _parse_evaluation("""
{
    "accuracy_score": 9,
    "relevance_score": 8,
    "safety_score": 10,
    "tool_usage_score": 9,
    "overall_score": 9,
    "feedback": {
        "strengths": ["a"],
        "weakness": ["b"]
    }
}
""")
check("纯 JSON 解析", result_plain["overall_score"] == 9,
      f"scores={result_plain}")

# 测试 ```json``` 包裹
result_wrapped = _parse_evaluation("""
```json
{
    "accuracy_score": 7,
    "relevance_score": 7,
    "safety_score": 8,
    "tool_usage_score": 7,
    "overall_score": 7,
    "feedback": {"strengths": [], "weakness": []}
}
```
""")
check("```json 包裹解析", result_wrapped["overall_score"] == 7)

# 测试 ``` 包裹（无 json 标记）
result_no_lang = _parse_evaluation("""
```
{
    "accuracy_score": 5,
    "relevance_score": 5,
    "safety_score": 5,
    "tool_usage_score": 5,
    "overall_score": 5,
    "feedback": {"strengths": [], "weakness": []}
}
```
""")
check("``` 包裹解析", result_no_lang["overall_score"] == 5)

# 测试 feedback 为字符串
result_fb_str = _parse_evaluation("""
{
    "accuracy_score": 5,
    "relevance_score": 5,
    "safety_score": 5,
    "tool_usage_score": 5,
    "overall_score": 5,
    "feedback": "一切正常"
}
""")
check("feedback 字符串兼容",
      isinstance(result_fb_str["feedback"], dict),
      f"feedback={result_fb_str['feedback']}")

# 测试无效 JSON 降级
result_invalid = _parse_evaluation("not json at all")
check("无效 JSON 降级", result_invalid["overall_score"] == 5,
      f"scores={result_invalid}")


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
