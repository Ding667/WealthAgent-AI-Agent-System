# -*- coding: utf-8 -*-
"""Phase 10-3: Conversation Memory 对话记忆系统 测试"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests

API = "http://127.0.0.1:8000/api"
OK = FAIL = 0


def check(label, ok, detail=""):
    global OK, FAIL
    mark = "PASS" if ok else "FAIL"
    print(f"  {mark}: {label}")
    if detail:
        print(f"    -> {detail}")
    if ok:
        OK += 1
    else:
        FAIL += 1


# ============================================================
print("=" * 60)
print("[SETUP] 创建两个用户: user_a, user_b")
print("=" * 60)

r = requests.post(f"{API}/auth/register", params={"username": "s103_a", "password": "pass"})
r = requests.post(f"{API}/auth/login",    params={"username": "s103_a", "password": "pass"}).json()
token_a = r["data"]["token"]
headers_a = {"Authorization": f"Bearer {token_a}"}

r = requests.post(f"{API}/auth/register", params={"username": "s103_b", "password": "pass"})
r = requests.post(f"{API}/auth/login",    params={"username": "s103_b", "password": "pass"}).json()
token_b = r["data"]["token"]
headers_b = {"Authorization": f"Bearer {token_b}"}

# ============================================================
print()
print("=" * 60)
print("[TEST 1] 创建 Conversation → 返回 session_id")
print("=" * 60)

r = requests.post(f"{API}/conversations", params={"title": "基金咨询"}, headers=headers_a)
check("POST conversations HTTP 200", r.status_code == 200)
session_a = r.json()
check("session_id returned", session_a.get("session_id", 0) > 0, f"id={session_a.get('session_id')}")
check("title correct", session_a.get("title") == "基金咨询")
print(f"  -> session: {session_a}")

# ============================================================
print()
print("=" * 60)
print("[TEST 2] 第一轮对话 — 保存 user message")
print("=" * 60)

r = requests.post(
    f"{API}/chat",
    params={"message": "我喜欢低风险投资", "session_id": session_a["session_id"]},
    headers=headers_a,
)
check("chat round1 HTTP 200", r.status_code == 200)
data1 = r.json()
check("answer present", len(data1.get("answer", "")) > 10, f"len={len(data1['answer'])}")
print(f"  -> Q: 我喜欢低风险投资")
print(f"  -> A: {data1['answer'][:120]}...")

# 验证消息已保存
r = requests.get(f"{API}/conversations/{session_a['session_id']}/messages", headers=headers_a)
check("GET messages HTTP 200", r.status_code == 200)
msgs1 = r.json()
check("2 messages in session (user+assistant)", len(msgs1) == 2, f"count={len(msgs1)}")
if len(msgs1) >= 2:
    check("first is user", msgs1[0]["role"] == "user")
    check("second is assistant", msgs1[1]["role"] == "assistant")
    check("user msg content correct", msgs1[0]["content"] == "我喜欢低风险投资")
    print(f"  -> msg[0]: [{msgs1[0]['role']}] {msgs1[0]['content'][:50]}...")
    print(f"  -> msg[1]: [{msgs1[1]['role']}] {msgs1[1]['content'][:80]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 3] 第二轮对话 — AI 引用上一轮偏好")
print("=" * 60)

r = requests.post(
    f"{API}/chat",
    params={"message": "推荐基金", "session_id": session_a["session_id"]},
    headers=headers_a,
)
check("chat round2 HTTP 200", r.status_code == 200)
data2 = r.json()
answer2 = data2.get("answer", "")
check("answer present", len(answer2) > 20, f"len={len(answer2)}")

# AI 应引用上一轮的低风险偏好
has_pref = any(kw in answer2 for kw in ["低风险", "保守", "风险偏好", "债券", "稳健"])
check("AI references previous preference", has_pref, f"preview: {answer2[:120]}...")

print(f"  -> Q: 推荐基金")
print(f"  -> A: {answer2[:150]}...")

# 验证现在有 4 条消息
r = requests.get(f"{API}/conversations/{session_a['session_id']}/messages", headers=headers_a)
msgs2 = r.json()
check("4 messages after round2", len(msgs2) == 4, f"count={len(msgs2)}")
for i, m in enumerate(msgs2):
    role_tag = "U" if m["role"] == "user" else "A"
    print(f"  -> [{role_tag}] {m['content'][:60]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 4] 用户隔离 — user_b 不能访问 user_a 的 session")
print("=" * 60)

r = requests.get(f"{API}/conversations/{session_a['session_id']}/messages", headers=headers_b)
check("user_b denied access (404)", r.status_code == 404, f"status={r.status_code}")
print(f"  -> response: {r.json().get('detail', 'N/A')}")

# user_b 查询自己的会话列表应为空
r = requests.get(f"{API}/conversations", headers=headers_b)
check("user_b sessions list", r.status_code == 200)
b_sessions = r.json()
check("user_b has 0 sessions", len(b_sessions) == 0, f"count={len(b_sessions)}")

# ============================================================
print()
print("=" * 60)
print("[TEST 5] 历史查询 — 消息顺序正确")
print("=" * 60)

r = requests.get(f"{API}/conversations/{session_a['session_id']}/messages", headers=headers_a)
msgs = r.json()

# 验证按时间升序（最早→最新）
timestamps = [m["created_at"] for m in msgs]
check("messages sorted asc", all(timestamps[i] <= timestamps[i+1] for i in range(len(timestamps)-1)))

# 验证角色交替
roles_seq = [m["role"] for m in msgs]
expected = ["user", "assistant", "user", "assistant"]
check("roles alternate (U-A-U-A)", roles_seq == expected, f"got: {roles_seq}")

print(f"  -> message roles: {roles_seq}")
print(f"  -> first message: {msgs[0]['content'][:60]}...")
print(f"  -> last message:  {msgs[-1]['content'][:60]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 6] 会话列表 — 用户可查看自己的 sessions")
print("=" * 60)

r = requests.get(f"{API}/conversations", headers=headers_a)
check("GET sessions HTTP 200", r.status_code == 200)
sessions = r.json()
check("user_a has sessions", len(sessions) > 0, f"count={len(sessions)}")
if sessions:
    check("session_id matches", sessions[0]["session_id"] == session_a["session_id"])
    print(f"  -> sessions: {sessions}")

# ============================================================
print()
print("=" * 60)
print("[TEST 7] 向后兼容 — 无 session_id 仍正常工作")
print("=" * 60)

r = requests.post(f"{API}/chat", params={"message": "你好"}, headers=headers_a)
check("chat HTTP 200 (no session_id)", r.status_code == 200)
data_no_sess = r.json()
check("answer present", len(data_no_sess.get("answer", "")) > 5, f"len={len(data_no_sess['answer'])}")
check("memory_status present", "memory_status" in data_no_sess)
print(f"  -> A: {data_no_sess['answer'][:100]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 8] Memory + Conversation 并存")
print("=" * 60)

r = requests.get(f"{API}/memory", headers=headers_a)
check("memory HTTP 200", r.status_code == 200)
memories = r.json()
check("memories exist (round1 preference)", len(memories) > 0, f"count={len(memories)}")

# ============================================================
print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
