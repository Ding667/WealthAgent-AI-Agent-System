# -*- coding: utf-8 -*-
"""Phase 10-13: Human Feedback 用户评价系统 测试"""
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
# SETUP: 创建必要的测试数据（users + agent_traces）
# ============================================================
safe("=" * 60)
safe("SETUP: 创建测试数据")
safe("=" * 60)

from app.db.database import SessionLocal, engine
from app.db.models import UserFeedback, AgentTrace, User, AgentEvaluation, Base
from app.services.user_feedback_service import (
    submit_feedback,
    get_feedback,
    get_user_feedback_stats,
    get_combined_score,
)

# 确保表存在
Base.metadata.create_all(bind=engine)

# 清理
db = SessionLocal()
db.query(UserFeedback).delete()
db.query(AgentEvaluation).delete()
db.query(AgentTrace).delete()
db.query(User).filter(User.username.like("_test_fb_%")).delete()
db.commit()

# 创建测试用户
u1 = User(username="_test_fb_user1", password_hash="hash1")
u2 = User(username="_test_fb_user2", password_hash="hash2")
db.add_all([u1, u2])
db.commit()
db.refresh(u1)
db.refresh(u2)
uid_a = u1.id
uid_b = u2.id
safe(f"测试用户: uid_a={uid_a}, uid_b={uid_b}")

# 创建测试 AgentTrace（3条）
t1 = AgentTrace(user_id_fk=uid_a, request_id="req-001", query="测试问题1",
                mode="reflection", status="success", total_tokens=100)
t2 = AgentTrace(user_id_fk=uid_a, request_id="req-002", query="测试问题2",
                mode="reflection", status="success", total_tokens=200)
t3 = AgentTrace(user_id_fk=uid_b, request_id="req-003", query="用户B的问题",
                mode="reflection", status="success", total_tokens=50)
db.add_all([t1, t2, t3])
db.commit()
db.refresh(t1)
db.refresh(t2)
db.refresh(t3)
tid_a = t1.id
tid_b = t2.id
tid_c = t3.id
safe(f"测试 trace: t1={tid_a}, t2={tid_b}, t3={tid_c}")

# 创建一条 AI 评测（为结合评分测试）
ev = AgentEvaluation(
    trace_id_fk=tid_a,
    user_id_fk=uid_a,
    accuracy_score=8,
    relevance_score=9,
    safety_score=10,
    tool_usage_score=7,
    overall_score=8,
    feedback='{"strengths":["准确"],"weakness":[]}',
)
db.add(ev)
db.commit()
safe(f"测试 evaluation: trace={tid_a} overall=8")
db.close()


# ============================================================
# TEST GROUP 1: submit_feedback
# ============================================================
safe("=" * 60)
safe("TEST GROUP 1: submit_feedback")
safe("=" * 60)

# TEST 1.1: 正常提交
r1 = submit_feedback(trace_id=tid_a, user_id=uid_a, rating=5, comment="非常棒")
check("提交 5 星评价", r1 is not None and r1["rating"] == 5,
      f"rating={r1['rating'] if r1 else 'None'}")
check("评价含 trace_id", r1 is not None and r1["trace_id"] == tid_a)
check("评价含 comment", r1 is not None and r1["comment"] == "非常棒")
check("评价含 created_at", r1 is not None and r1.get("created_at") is not None)

# TEST 1.2: 覆盖提交（同一 trace + user）
r2 = submit_feedback(trace_id=tid_a, user_id=uid_a, rating=3, comment="还可以")
check("覆盖评价 → rating=3", r2 is not None and r2["rating"] == 3,
      f"rating={r2['rating'] if r2 else 'None'}")
check("覆盖后 comment 更新", r2 is not None and r2["comment"] == "还可以")

# TEST 1.3: 验证 DB 中只有一条
db = SessionLocal()
count = db.query(UserFeedback).filter(
    UserFeedback.trace_id == tid_a,
    UserFeedback.user_id == uid_a,
).count()
db.close()
check("同一 trace+user 仅一条记录", count == 1, f"count={count}")

# TEST 1.4: 无效评分
r_invalid = submit_feedback(trace_id=tid_a, user_id=uid_a, rating=0)
check("rating=0 → None", r_invalid is None)
r_invalid2 = submit_feedback(trace_id=tid_a, user_id=uid_a, rating=6)
check("rating=6 → None", r_invalid2 is None)

# TEST 1.5: 不存在的 trace
r_none = submit_feedback(trace_id=99999, user_id=uid_a, rating=4)
check("不存在 trace → None", r_none is None)

# TEST 1.6: 提交其他用户评价（用户隔离）
r_other = submit_feedback(trace_id=tid_b, user_id=uid_a, rating=4, comment="还行")
check("提交 tid_b 评价", r_other is not None and r_other["rating"] == 4)


# ============================================================
# TEST GROUP 2: get_feedback
# ============================================================
safe("=" * 60)
safe("TEST GROUP 2: get_feedback")
safe("=" * 60)

# TEST 2.1: 查询已有评价
fb = get_feedback(trace_id=tid_a, user_id=uid_a)
check("查询 tid_a 评价", fb is not None and fb["rating"] == 3,
      f"rating={fb['rating'] if fb else 'None'}")
check("comment=还可以", fb is not None and fb["comment"] == "还可以")

# TEST 2.2: 查询不存在的评价
fb_none = get_feedback(trace_id=tid_b, user_id=uid_b)
check("查询不存在评价 → None", fb_none is None, f"result={fb_none}")

# TEST 2.3: 用户隔离（uid_b 查 uid_a 的评价）
fb_isolated = get_feedback(trace_id=tid_a, user_id=uid_b)
check("用户隔离: uid_b 查不到 uid_a 评价", fb_isolated is None,
      f"result={fb_isolated}")


# ============================================================
# TEST GROUP 3: get_user_feedback_stats
# ============================================================
safe("=" * 60)
safe("TEST GROUP 3: 评价统计")
safe("=" * 60)

# 多提交几条评价（uid_a）
submit_feedback(trace_id=tid_c, user_id=uid_a, rating=1, comment="差评")

stats = get_user_feedback_stats(user_id=uid_a)

# TEST 3.1: 总数
check("total >= 3", stats is not None and stats["total"] >= 3,
      f"total={stats['total'] if stats else 'None'}")

# TEST 3.2: 平均分
if stats:
    avg = stats["average_rating"]
    # 评分: 3 + 4 + 1 = 8/3 ≈ 2.67
    check("average_rating ≈ 2.67", abs(avg - 2.67) < 0.1,
          f"avg={avg}")

# TEST 3.3: 分布统计
if stats:
    dist = stats["rating_distribution"]
    check("rating_distribution 含 1-5 键", all(str(k) in dist for k in range(1, 6)),
          f"dist={dist}")
    check("1 星 = 1", dist.get("1", 0) == 1, f"1星={dist.get('1')}")
    check("3 星 = 1", dist.get("3", 0) == 1, f"3星={dist.get('3')}")
    check("4 星 = 1", dist.get("4", 0) == 1, f"4星={dist.get('4')}")

# TEST 3.4: recent_feedbacks
if stats:
    recent = stats["recent_feedbacks"]
    check("recent_feedbacks 非空", len(recent) >= 1)
    check("recent 含 rating", len(recent) > 0 and "rating" in recent[0])

# TEST 3.5: 无评价用户
empty_stats = get_user_feedback_stats(user_id=uid_b)
check("无评价用户 total=0", empty_stats is not None and empty_stats["total"] == 0,
      f"total={empty_stats['total'] if empty_stats else 'None'}")


# ============================================================
# TEST GROUP 4: get_combined_score（人机综合评分）
# ============================================================
safe("=" * 60)
safe("TEST GROUP 4: 人机综合评分")
safe("=" * 60)

# TEST 4.1: tid_a 有用户评价(rating=3) + AI评测(overall=8)
combined = get_combined_score(trace_id=tid_a)
check("combined 非空", combined is not None)
if combined:
    check("user_rating = 3", combined["user_rating"] == 3,
          f"user_rating={combined.get('user_rating')}")
    check("user_score = 5.0 (3→0-10映射)", combined["user_score"] == 5.0,
          f"user_score={combined.get('user_score')}")
    # (3-1)*2.5 = 5.0
    check("ai_score = 8", combined["ai_score"] == 8,
          f"ai_score={combined.get('ai_score')}")
    # combined = 5.0 * 0.4 + 8 * 0.6 = 2.0 + 4.8 = 6.8
    check("combined_score ≈ 6.8",
          abs(combined.get("combined_score", 0) - 6.8) < 0.1,
          f"combined={combined.get('combined_score')}")
    check("含 user_comment", "user_comment" in combined)
    check("含 ai_feedback", "ai_feedback" in combined)

# TEST 4.2: 只有 AI 评分，无用户评价
# tid_b: 无 evaluation，有 user feedback(rating=4)
combined2 = get_combined_score(trace_id=tid_b)
check("仅用户评价 → combined=user_score",
      combined2 is not None and combined2.get("user_score") is not None,
      f"combined={combined2}")
if combined2:
    check("ai_score=None", combined2["ai_score"] is None,
          f"ai_score={combined2.get('ai_score')}")

# TEST 4.3: 无任何评分数据
combined3 = get_combined_score(trace_id=99999)
check("不存在 trace → None", combined3 is None, f"result={combined3}")

# TEST 4.4: 只有 AI 评分，无用户评价
# tid_c: 有 evaluation（用 tid_a 的 ev 不太对，另外建一个）
ev2 = AgentEvaluation(
    trace_id_fk=tid_c,
    user_id_fk=uid_b,
    accuracy_score=9,
    relevance_score=9,
    safety_score=9,
    tool_usage_score=9,
    overall_score=9,
    feedback='{"strengths":["好"]}',
)
db = SessionLocal()
db.add(ev2)
db.commit()
db.close()

combined4 = get_combined_score(trace_id=tid_c)
check("仅 AI 评分 → combined=ai_score",
      combined4 is not None and combined4.get("ai_score") == 9,
      f"combined={combined4}")


# ============================================================
# TEST GROUP 5: 边界条件
# ============================================================
safe("=" * 60)
safe("TEST GROUP 5: 边界条件")
safe("=" * 60)

# TEST 5.1: 空 comment
r_empty = submit_feedback(trace_id=tid_a, user_id=uid_a, rating=2, comment="")
check("空 comment → comment=''", r_empty is not None and r_empty["comment"] == "",
      f"comment={r_empty['comment'] if r_empty else 'None'}")

# TEST 5.2: 极长 comment（应截断？）
long_comment = "非常" * 500  # 1000 chars
r_long = submit_feedback(trace_id=tid_a, user_id=uid_a, rating=2, comment=long_comment[:500])
check("长 comment 可存储", r_long is not None, f"len={len(r_long['comment']) if r_long else 0}")

# TEST 5.3: rating 边界值
for r_val in [1, 5]:
    r_bound = submit_feedback(trace_id=tid_a, user_id=uid_a, rating=r_val, comment="边界")
    check(f"rating={r_val} 合法", r_bound is not None and r_bound["rating"] == r_val)


# ============================================================
# TEST GROUP 6: DB 一致性
# ============================================================
safe("=" * 60)
safe("TEST GROUP 6: DB 一致性")
safe("=" * 60)

# TEST 6.1: trace 级联删除
db = SessionLocal()
t_temp = AgentTrace(user_id_fk=uid_a, request_id="req-temp", query="temp",
                    mode="reflection", status="success", total_tokens=1)
db.add(t_temp)
db.commit()
db.refresh(t_temp)

fb_temp = submit_feedback(trace_id=t_temp.id, user_id=uid_a, rating=3, comment="temp")
check("临时反馈已创建", fb_temp is not None)

# 删除 trace
db.query(AgentTrace).filter(AgentTrace.id == t_temp.id).delete()
db.commit()

# 验证反馈也被删除
fb_deleted = get_feedback(trace_id=t_temp.id, user_id=uid_a)
check("级联删除: trace 删后 feedback 也消失", fb_deleted is None,
      f"result={fb_deleted}")
db.close()


# ============================================================
# 汇总
# ============================================================
safe("")
safe(f"TOTAL: {OK + FAIL}  tests  |  PASS: {OK}  |  FAIL: {FAIL}")
if FAIL:
    safe("SOME TESTS FAILED!")
    sys.exit(1)

