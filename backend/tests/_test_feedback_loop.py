# -*- coding: utf-8 -*-
"""Phase 10-21: User Feedback Learning Loop 用户反馈学习闭环 测试"""
import os
import sys
import json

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
# SETUP
# ============================================================
from app.db.database import SessionLocal, engine
from app.db.models import (
    UserFeedback, AgentTrace, AgentEvaluation,
    AgentFeedbackReport, User, PromptTemplate, Base
)
from sqlalchemy import inspect

Base.metadata.create_all(bind=engine)

# 确保有测试用户
db = SessionLocal()
try:
    user = db.query(User).filter(User.username == "testuser").first()
    if not user:
        user = User(username="testuser", password_hash="test_hash")
        db.add(user)
        db.commit()
        db.refresh(user)
    TEST_USER_ID = user.id

    # 确保有测试 trace
    trace1 = db.query(AgentTrace).filter(AgentTrace.id == 9991).first()
    if not trace1:
        trace1 = AgentTrace(
            id=9991, user_id_fk=TEST_USER_ID,
            query="测试查询: 新能源基金风险分析",
            request_id="test-req-001", mode="direct", status="success",
            total_tokens=100,
        )
        db.add(trace1)
    trace2 = db.query(AgentTrace).filter(AgentTrace.id == 9992).first()
    if not trace2:
        trace2 = AgentTrace(
            id=9992, user_id_fk=TEST_USER_ID,
            query="测试查询: 债券基金收益计算",
            request_id="test-req-002", mode="planning", status="success",
            total_tokens=200,
        )
        db.add(trace2)
    trace3 = db.query(AgentTrace).filter(AgentTrace.id == 9993).first()
    if not trace3:
        trace3 = AgentTrace(
            id=9993, user_id_fk=TEST_USER_ID,
            query="测试查询: 混合基金风险评估",
            request_id="test-req-003", mode="reflection", status="success",
            total_tokens=300,
        )
        db.add(trace3)
    trace4 = db.query(AgentTrace).filter(AgentTrace.id == 9994).first()
    if not trace4:
        trace4 = AgentTrace(
            id=9994, user_id_fk=TEST_USER_ID,
            query="测试查询: 指数基金对比",
            request_id="test-req-004", mode="direct", status="success",
            total_tokens=150,
        )
        db.add(trace4)
    trace5 = db.query(AgentTrace).filter(AgentTrace.id == 9995).first()
    if not trace5:
        trace5 = AgentTrace(
            id=9995, user_id_fk=TEST_USER_ID,
            query="测试查询: 行业基金选择",
            request_id="test-req-005", mode="direct", status="success",
            total_tokens=120,
        )
        db.add(trace5)
    db.commit()

    # 清空旧反馈/评测
    for tid in [9991, 9992, 9993, 9994, 9995]:
        db.query(UserFeedback).filter(UserFeedback.trace_id == tid).delete()
        db.query(AgentEvaluation).filter(AgentEvaluation.trace_id_fk == tid).delete()
    db.commit()
finally:
    db.close()

from app.services.user_feedback_service import (
    save_feedback,
    submit_feedback,
    get_feedback,
    get_user_feedback_stats,
    get_combined_score,
    analyze_feedback,
    get_bad_cases,
)
from app.services.feedback_service import generate_feedback_report, get_latest_report
from app.services.optimization_service import get_active_optimization_config

# ============================================================
# TEST GROUP 1: 模型字段验证
# ============================================================
safe("=" * 60)
safe("TEST GROUP 1: 模型字段")
safe("=" * 60)

inspector = inspect(engine)
cols = {c["name"] for c in inspector.get_columns("user_feedbacks")}

check("UserFeedback 含 id", "id" in cols)
check("UserFeedback 含 user_id", "user_id" in cols)
check("UserFeedback 含 trace_id", "trace_id" in cols)
check("UserFeedback 含 rating", "rating" in cols)
check("UserFeedback 含 comment", "comment" in cols)
check("UserFeedback 含 feedback (NEW)", "feedback" in cols)
check("UserFeedback 含 source (NEW)", "source" in cols)
check("UserFeedback 含 created_at", "created_at" in cols)

# AgentTrace 字段
trace_cols = {c["name"] for c in inspector.get_columns("agent_traces")}
check("AgentTrace 含 query", "query" in trace_cols)
check("AgentTrace 含 mode", "mode" in trace_cols)

# AgentEvaluation 字段
ev_cols = {c["name"] for c in inspector.get_columns("agent_evaluations")}
check("AgentEvaluation 含 overall_score", "overall_score" in ev_cols)
check("AgentEvaluation 含 safety_score", "safety_score" in ev_cols)

# ============================================================
# TEST GROUP 2: save_feedback 基础
# ============================================================
safe("=" * 60)
safe("TEST GROUP 2: save_feedback 基础")
safe("=" * 60)

r1 = save_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=5,
                   comment="回答非常准确")
check("save_feedback 返回 dict", isinstance(r1, dict))
check("save_feedback rating=5 正确", r1 and r1["rating"] == 5)
check("save_feedback comment 正确", r1 and r1["comment"] == "回答非常准确")
check("save_feedback source=user", r1 and r1["source"] == "user")
check("save_feedback 含 created_at", r1 and r1.get("created_at") is not None)

# 无效评分
r_inv = save_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=0)
check("save_feedback rating=0 拒绝", r_inv is None)
r_inv6 = save_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=6)
check("save_feedback rating=6 拒绝", r_inv6 is None)

# 不存在的 trace
r_no_tr = save_feedback(trace_id=99999, user_id=TEST_USER_ID, rating=3)
check("save_feedback 不存在 trace 返回 None", r_no_tr is None)

# ============================================================
# TEST GROUP 3: save_feedback 结构化反馈
# ============================================================
safe("=" * 60)
safe("TEST GROUP 3: save_feedback 结构化")
safe("=" * 60)

structured = json.dumps({
    "category": "accuracy",
    "issue": "数据引用有误",
    "expected": "应引用最新净值数据",
})

r2 = save_feedback(
    trace_id=9992, user_id=TEST_USER_ID, rating=2,
    comment="数据不太对",
    feedback=structured,
    source="user",
)
check("结构化 feedback 保存成功", r2 is not None)
check("结构化 feedback 内容", r2 and r2.get("feedback") == structured)
check("结构化 source=user", r2 and r2.get("source") == "user")

# auto 来源
r_auto = save_feedback(
    trace_id=9993, user_id=TEST_USER_ID, rating=3,
    comment="自动生成", source="auto",
)
check("auto 来源保存成功", r_auto is not None)
check("auto 来源 source=auto", r_auto and r_auto["source"] == "auto")

# admin 来源
r_admin = save_feedback(
    trace_id=9994, user_id=TEST_USER_ID, rating=5,
    comment="管理员审核通过",
    feedback=json.dumps({"category": "compliance", "issue": "无"}),
    source="admin",
)
check("admin 来源保存成功", r_admin is not None)
check("admin 来源 source=admin", r_admin and r_admin["source"] == "admin")

# ============================================================
# TEST GROUP 4: submit_feedback 旧版兼容
# ============================================================
safe("=" * 60)
safe("TEST GROUP 4: submit_feedback 旧版")
safe("=" * 60)

r_old = submit_feedback(trace_id=9995, user_id=TEST_USER_ID, rating=4,
                        comment="旧版API测试")
check("submit_feedback 旧版正常", r_old is not None)
check("submit_feedback rating正确", r_old and r_old["rating"] == 4)
check("submit_feedback source默认user", r_old and r_old["source"] == "user")

# 覆盖更新
r_upd = submit_feedback(trace_id=9995, user_id=TEST_USER_ID, rating=1,
                        comment="更新后的评价")
check("旧版 upsert 更新成功", r_upd and r_upd["rating"] == 1)

# ============================================================
# TEST GROUP 5: get_feedback / stats
# ============================================================
safe("=" * 60)
safe("TEST GROUP 5: get_feedback / stats")
safe("=" * 60)

fb = get_feedback(trace_id=9991, user_id=TEST_USER_ID)
check("get_feedback 查到", fb is not None)
check("get_feedback rating=5", fb and fb["rating"] == 5)

fb_none = get_feedback(trace_id=99999, user_id=TEST_USER_ID)
check("get_feedback 不存在返回 None", fb_none is None)

stats = get_user_feedback_stats(user_id=TEST_USER_ID)
check("stats total >= 5", stats and stats["total"] >= 5)
check("stats 含 average_rating", stats and "average_rating" in stats)
check("stats 含 rating_distribution", stats and "rating_distribution" in stats)
check("stats 含 recent_feedbacks", stats and "recent_feedbacks" in stats)
check("rating_distribution 含 1-5键",
      stats and all(str(k) in stats["rating_distribution"] for k in range(1, 6)))

# ============================================================
# TEST GROUP 6: get_combined_score 人机综合评分
# ============================================================
safe("=" * 60)
safe("TEST GROUP 6: get_combined_score")
safe("=" * 60)

# 插入 AI 评测
db = SessionLocal()
try:
    ev1 = AgentEvaluation(
        trace_id_fk=9991, user_id_fk=TEST_USER_ID,
        accuracy_score=9, relevance_score=8, safety_score=10,
        tool_usage_score=9, overall_score=9,
        feedback=json.dumps({
            "strengths": ["数据准确"], "weakness": ["可补充图表"]
        }, ensure_ascii=False),
    )
    ev2 = AgentEvaluation(
        trace_id_fk=9992, user_id_fk=TEST_USER_ID,
        accuracy_score=3, relevance_score=4, safety_score=5,
        tool_usage_score=3, overall_score=4,
        feedback=json.dumps({
            "strengths": [], "weakness": ["数据引用错误", "风险提示不足"]
        }, ensure_ascii=False),
    )
    ev3 = AgentEvaluation(
        trace_id_fk=9993, user_id_fk=TEST_USER_ID,
        accuracy_score=2, relevance_score=3, safety_score=2,
        tool_usage_score=4, overall_score=3,
        feedback=json.dumps({
            "strengths": [],
            "weakness": ["回答不准确", "存在金融幻觉", "风险遗漏"]
        }, ensure_ascii=False),
    )
    db.add_all([ev1, ev2, ev3])
    db.commit()
finally:
    db.close()

# 有用户评分 + AI 评分
combined1 = get_combined_score(trace_id=9991)
check("combined: trace_id 正确", combined1 and combined1["trace_id"] == 9991)
check("combined: user_rating=5", combined1 and combined1["user_rating"] == 5)
check("combined: ai_score=9", combined1 and combined1["ai_score"] == 9.0)
# 综合分: user_score=(5-1)*2.5=10.0, ai=9.0 → 10*0.4+9*0.6=9.4
check("combined: combined_score=9.4",
      combined1 and combined1["combined_score"] == 9.4)

# 低分 case
combined2 = get_combined_score(trace_id=9992)
check("combined low: user_rating=2", combined2 and combined2["user_rating"] == 2)
check("combined low: ai_score=4", combined2 and combined2["ai_score"] == 4.0)
# user=(2-1)*2.5=2.5, ai=4 → 2.5*0.4+4*0.6=3.4
check("combined low: combined=3.4",
      combined2 and combined2["combined_score"] == 3.4)

# 不存在
check("combined 不存在返回 None",
      get_combined_score(trace_id=99999) is None)

# ============================================================
# TEST GROUP 7: analyze_feedback 反馈分析
# ============================================================
safe("=" * 60)
safe("TEST GROUP 7: analyze_feedback")
safe("=" * 60)

analysis = analyze_feedback(user_id=TEST_USER_ID)
check("analyze_feedback 返回 dict", isinstance(analysis, dict))
check("analyze: total_feedback > 0", analysis and analysis["total_feedback"] > 0)
check("analyze: 含 avg_user_rating", analysis and "avg_user_rating" in analysis)
check("analyze: 含 avg_ai_score", analysis and "avg_ai_score" in analysis)
check("analyze: 含 rating_distribution", analysis and "rating_distribution" in analysis)
check("analyze: 含 issue_categories", analysis and "issue_categories" in analysis)
check("analyze: 含 alignment_rate", analysis and "alignment_rate" in analysis)
check("analyze: 含 bad_case_count", analysis and "bad_case_count" in analysis)
check("analyze: 含 top_issues", analysis and "top_issues" in analysis)

# 全局分析
global_analysis = analyze_feedback()
check("analyze 全局返回 dict", isinstance(global_analysis, dict))

# 空数据分析
from datetime import datetime, timedelta
empty = analyze_feedback(
    start_time=datetime(2020, 1, 1),
    end_time=datetime(2020, 1, 2),
)
check("analyze 无数据时 total=0", empty and empty["total_feedback"] == 0)

# ============================================================
# TEST GROUP 8: get_bad_cases Bad Case 提取
# ============================================================
safe("=" * 60)
safe("TEST GROUP 8: get_bad_cases")
safe("=" * 60)

cases = get_bad_cases(limit=10, user_id=TEST_USER_ID)
check("get_bad_cases 返回列表", isinstance(cases, list))
check("get_bad_cases 含 bad case", len(cases) > 0)

# 检查结构
if cases:
    c = cases[0]
    check("bad_case 含 trace_id", "trace_id" in c)
    check("bad_case 含 query", "query" in c)
    check("bad_case 含 source", "source" in c)
    check("bad_case 含 user_rating", "user_rating" in c or "ai_score" in c)
    check("bad_case 含 severity", "severity" in c)

# 过滤参数
cases_high_rating = get_bad_cases(min_rating=3, max_ai_score=3, user_id=TEST_USER_ID)
check("get_bad_cases 过滤参数有效", isinstance(cases_high_rating, list))

# 全局查询
all_cases = get_bad_cases(limit=50)
check("get_bad_cases 全局查询", isinstance(all_cases, list))

# 限制条数
cases_limit = get_bad_cases(limit=2, user_id=TEST_USER_ID)
check("get_bad_cases limit=2", len(cases_limit) <= 2)

# ============================================================
# TEST GROUP 9: 反馈学习闭环流程
# ============================================================
safe("=" * 60)
safe("TEST GROUP 9: 学习闭环流程")
safe("=" * 60)

# Step 1: User Rating（已在上方完成）
# Step 2: Feedback → 评分数据
check("闭环 Step1: 用户评价已入库",
      get_user_feedback_stats(TEST_USER_ID)["total"] >= 5)

# Step 3: Evaluation → AI 评测
combined = get_combined_score(trace_id=9991)
check("闭环 Step2: AI评测完成", combined and combined["ai_score"] is not None)

# Step 4: Bad Case 库
cases = get_bad_cases(limit=5, user_id=TEST_USER_ID)
check("闭环 Step3: Bad Case库提取", len(cases) > 0)

# Step 5: analyze → 反馈报告
analysis = analyze_feedback(user_id=TEST_USER_ID)
check("闭环 Step4: 反馈分析完成", analysis and "total_feedback" in analysis)
check("闭环 Step4: 问题分类", analysis and len(analysis.get("issue_categories", {})) > 0)

# Step 6: Prompt 优化 (通过 optimization_service)
config = get_active_optimization_config()
check("闭环 Step5: 优化配置生成", config is not None)
check("闭环 Step5: 配置含 force_tools", hasattr(config, "force_tools"))
check("闭环 Step5: 配置含 required_sections", hasattr(config, "required_sections"))
check("闭环 Step5: 配置含 prompt_appendix", hasattr(config, "prompt_appendix"))

# 验证闭环完整链路
check("闭环完整: UserRating→Feedback→Evaluation→BadCase→PromptOpt",
      (get_user_feedback_stats(TEST_USER_ID)["total"] >= 5 and
       get_combined_score(9991) is not None and
       len(get_bad_cases(limit=5, user_id=TEST_USER_ID)) > 0 and
       config is not None))

# ============================================================
# TEST GROUP 10: 边界条件
# ============================================================
safe("=" * 60)
safe("TEST GROUP 10: 边界条件")
safe("=" * 60)

# 长评论
long_text = "反馈内容" * 100
r_long = save_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=3,
                        comment=long_text)
check("长评论保存成功", r_long is not None)

# 特殊字符
r_special = save_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=3,
                           comment="包含特殊字符: \"quotes\" 'single' <tag> & 中文")
check("特殊字符保存成功", r_special is not None)

# 极大JSON
big_json = json.dumps({"key": "x" * 1000})
r_big = save_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=3,
                       feedback=big_json)
check("大 JSON feedback 保存成功", r_big is not None)

# 空反馈
r_empty = save_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=3)
check("空 comment/feedback 保存成功", r_empty is not None)

# 多次覆盖不报错
for i in range(3):
    r = save_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=3,
                       comment=f"覆盖第{i+1}次")
    assert r is not None
check("三次覆盖更新成功", True)

# ============================================================
# TEST GROUP 11: 旧版回归
# ============================================================
safe("=" * 60)
safe("TEST GROUP 11: 旧版 API 回归")
safe("=" * 60)

# 验证旧 chat.py 路由导入仍可用
from app.services.user_feedback_service import submit_feedback
check("submit_feedback 函数可用", callable(submit_feedback))

# 旧版 API 与新版等效
r_new = save_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=5, comment="新版")
r_old = submit_feedback(trace_id=9991, user_id=TEST_USER_ID, rating=5, comment="旧版")
check("新版/旧版返回结构一致",
      r_new and r_old and
      set(r_new.keys()) == set(r_old.keys()))

# ============================================================
# RESULT
# ============================================================
safe("=" * 60)
safe(f"TOTAL: {OK + FAIL} tests | PASS: {OK} | FAIL: {FAIL}")
safe("=" * 60)

if FAIL > 0:
    sys.exit(1)
