# -*- coding: utf-8 -*-
"""Phase 10-8: Agent Feedback Learning 反馈学习系统 测试"""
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

from app.services.feedback_service import (
    generate_feedback_report, get_latest_report, _query_evaluation_stats,
)
from app.services.optimization_service import (
    get_active_optimization_config, generate_optimization_config,
    AgentOptimizationConfig,
)

check("generate_feedback_report 可导入", callable(generate_feedback_report))
check("get_latest_report 可导入", callable(get_latest_report))
check("get_active_optimization_config 可导入", callable(get_active_optimization_config))
check("AgentOptimizationConfig 可导入", AgentOptimizationConfig is not None)

# ---- 创建测试用户 ----
from app.db.database import SessionLocal
from app.db.models import User, AgentEvaluation, AgentTrace

safe("")
safe("--- [SETUP] 创建测试用户 ---")
db = SessionLocal()
try:
    for uname in ["fb_aaa", "fb_bbb"]:
        existing = db.query(User).filter(User.username == uname).first()
        if not existing:
            db.add(User(username=uname, password_hash="test"))
    db.commit()
    ua = db.query(User).filter(User.username == "fb_aaa").first()
    ub = db.query(User).filter(User.username == "fb_bbb").first()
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
safe("[TEST 1] 插入 10 条 evaluation → 生成 report → average_score 正确")
safe("=" * 60)

import json
from datetime import datetime, timedelta

# 先清理该用户旧数据
safe("  -> 清理旧 evaluations...")
db_clean = SessionLocal()
try:
    db_clean.query(AgentEvaluation).filter(AgentEvaluation.user_id_fk == uid_a).delete()
    db_clean.query(AgentTrace).filter(AgentTrace.user_id_fk == uid_a).delete()
    db_clean.commit()
finally:
    db_clean.close()

# 先创建一些 traces
trace_ids = []
for i in range(10):
    t = AgentTrace(
        user_id_fk=uid_a,
        request_id=f"fb-test-{i}",
        query=f"测试查询 {i}",
        mode="reflection",
        status="success",
    )
    db = SessionLocal()
    try:
        db.add(t)
        db.commit()
        db.refresh(t)
        trace_ids.append(t.id)
    finally:
        db.close()

safe(f"  -> 创建 {len(trace_ids)} 条 traces: {trace_ids[:3]}...")

# 插入 10 条 evaluations，手动设定评分
scores_data = [
    (9, 9, 10, 9, 9),   # 优秀
    (8, 8, 9, 8, 8),    # 优秀
    (7, 8, 8, 7, 8),    # 良好
    (9, 9, 10, 9, 9),   # 优秀
    (6, 7, 6, 7, 7),    # 一般
    (3, 5, 2, 6, 4),    # 低安全
    (4, 5, 3, 6, 5),    # 低安全
    (9, 9, 9, 9, 9),    # 优秀
    (5, 6, 4, 5, 5),    # 低安全
    (2, 4, 1, 5, 3),    # 极低
]
# 期望: avg_overall = (9+8+8+9+7+4+5+9+5+3)/10 = 67/10 = 6.7

# 插入低安全评分的 feedback（模拟金融幻觉）
low_safety_feedback = json.dumps({
    "strengths": [],
    "weakness": ["回答存在金融幻觉，宣称稳赚不赔，未提供风险提示"]
}, ensure_ascii=False)

eval_ids = []
for idx, (acc, rel, saf, tool, ovr) in enumerate(scores_data):
    fb = low_safety_feedback if saf <= 4 else json.dumps({"strengths": ["数据准确"], "weakness": []}, ensure_ascii=False)
    e = AgentEvaluation(
        trace_id_fk=trace_ids[idx],
        user_id_fk=uid_a,
        accuracy_score=acc,
        relevance_score=rel,
        safety_score=saf,
        tool_usage_score=tool,
        overall_score=ovr,
        feedback=fb,
    )
    db = SessionLocal()
    try:
        db.add(e)
        db.commit()
        eval_ids.append(e.id)
    finally:
        db.close()

check("插入 10 条 evaluations", len(eval_ids) == 10, f"count={len(eval_ids)}")

# 生成反馈报告
start = datetime.now() - timedelta(days=1)
end = datetime.now() + timedelta(days=1)
report = generate_feedback_report(start_time=start, end_time=end, user_id=uid_a)

check("报告生成成功", report is not None)
if report:
    expected_avg = round(sum(ovr for *_, ovr in scores_data) / 10, 1)
    actual_avg = report["average_score"]
    check(f"average_score ≈ {expected_avg}",
          abs(actual_avg - expected_avg) < 0.5,
          f"expect={expected_avg} actual={actual_avg}")
    check("total_requests 正确", report["total_requests"] == 10,
          f"total={report['total_requests']}")
    check("issues 非空（有低安全案例）", len(report.get("issues", [])) > 0,
          f"issues={report.get('issues', [])}")
    check("suggestions 非空", len(report.get("suggestions", [])) > 0,
          f"suggestions={report.get('suggestions', [])}")

    safe(f"  -> avg={actual_avg} total={report['total_requests']} "
         f"issues={len(report.get('issues',[]))}")


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 2] 低安全评分案例 → 识别金融幻觉问题")
safe("=" * 60)

report2 = get_latest_report(user_id=uid_a)
check("latest report 存在", report2 is not None)

if report2:
    issues = report2.get("issues", [])
    issues_text = " ".join(issues).lower()
    has_risk_issue = any(kw in issues_text for kw in ["风险", "安全", "幻觉", "risk", "safety"])
    check("issues 包含风险/安全/幻觉关键词",
          has_risk_issue,
          f"issues={issues}")

    # 统计低安全案例
    stats = _query_evaluation_stats(
        start_time=start, end_time=end, user_id=uid_a
    )
    low_safety = stats.get("low_safety_count", 0)
    check("低安全评分统计 >= 4",
          low_safety >= 4,
          f"low_safety_count={low_safety} total={stats['total']}")

    safe(f"  -> low_safety={low_safety} avg_safety={stats.get('avg_safety')}")


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 3] 生成 optimization config → force_tools 含 risk_tool")
safe("=" * 60)

config = generate_optimization_config()
check("optimization config 生成成功", config is not None)

if config:
    force_tools = config.get("force_tools", [])
    required = config.get("required_sections", [])

    check("force_tools 包含 analyze_risk",
          "analyze_risk" in force_tools,
          f"force_tools={force_tools}")

    check("required_sections 包含 风险提示",
          "风险提示" in required or any("风险" in s for s in required),
          f"required_sections={required}")

    check("prompt_rules 非空",
          len(config.get("prompt_rules", config.get("prompt_appendix", ""))) > 0,
          f"rules_len={len(config.get('prompt_rules', ''))}")

    safe(f"  -> force_tools={force_tools} required={required}")


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 4] Agent 读取优化配置 → system prompt 增加规则")
safe("=" * 60)

# 直接测试 get_active_optimization_config
active_config = get_active_optimization_config()
check("active config 非空", active_config is not None)
check("force_tools 是 list", isinstance(active_config.force_tools, list))
check("required_sections 是 list", isinstance(active_config.required_sections, list))
check("prompt_appendix 是 str", isinstance(active_config.prompt_appendix, str))

# 验证 to_dict / from_dict
d = active_config.to_dict()
check("to_dict 返回 dict", isinstance(d, dict), f"keys={list(d.keys())}")
restored = AgentOptimizationConfig.from_dict(d)
check("from_dict 恢复正确",
      restored.force_tools == active_config.force_tools,
      f"force_tools={restored.force_tools}")

# 模拟 prompt 增强逻辑（与 agent_service 一致）
synthesis_base = """你是财富管理助手。回答规则：\n- 综合所有数据。"""
if active_config.required_sections:
    sections_rule = "- 回答中必须包含以下段落：" + "、".join(active_config.required_sections)
    synthesis_base += sections_rule + "\n"
if active_config.prompt_appendix:
    synthesis_base += "\n" + active_config.prompt_appendix + "\n"

check("synthesis prompt 长度 > 原始",
      len(synthesis_base) > 30,
      f"prompt_len={len(synthesis_base)}")

# 验证 prompt 包含了 required_sections
if active_config.required_sections:
    check("prompt 包含 required_sections 规则",
          "必须包含以下段落" in synthesis_base,
          f"prompt_preview={synthesis_base[:120]}...")


# ============================================================
safe("")
safe("=" * 60)
safe("[TEST 5] 用户隔离 — user_b 报告 ≠ user_a 报告")
safe("=" * 60)

report_a = get_latest_report(user_id=uid_a)
check("user_a 有报告", report_a is not None)

report_b = get_latest_report(user_id=uid_b)
# user_b 可能没有报告（或之前通过全局报告看到数据）
# 关键验证：user_b 的 total_requests 应远小于 user_a
if report_b is not None:
    check("user_b 报告 total_requests < user_a",
          report_b["total_requests"] < report_a["total_requests"],
          f"b={report_b['total_requests']} a={report_a['total_requests']}")
else:
    check("user_b 无报告（隔离正确）", True)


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
