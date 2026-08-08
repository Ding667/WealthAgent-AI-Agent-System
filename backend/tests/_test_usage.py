# -*- coding: utf-8 -*-
"""Phase 8-2: AI Token 使用统计 测试"""
import requests
import json

API = "http://127.0.0.1:8000/api"
OK = FAIL = 0

def check(label, ok):
    global OK, FAIL
    print(f"  {'PASS' if ok else 'FAIL'}: {label}")
    if ok: OK += 1
    else: FAIL += 1

# ============================================================
print("=" * 60)
print("[SETUP] 创建两个用户: user_a, user_b")
print("=" * 60)
# user_a
requests.post(f"{API}/auth/register", params={"username": "s82_a", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s82_a", "password": "pass"}).json()
token_a = r["data"]["token"]
headers_a = {"Authorization": f"Bearer {token_a}"}

# user_b
requests.post(f"{API}/auth/register", params={"username": "s82_b", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s82_b", "password": "pass"}).json()
token_b = r["data"]["token"]
headers_b = {"Authorization": f"Bearer {token_b}"}

# ============================================================
print()
print("=" * 60)
print("[TEST 1] 普通聊天 — AIUsage 自动保存")
print("=" * 60)
r = requests.post(f"{API}/chat", params={"message": "你好"}, headers=headers_a)
check("HTTP 200", r.status_code == 200)

r = requests.get(f"{API}/usage", headers=headers_a)
check("HTTP 200", r.status_code == 200)
records = r.json()
check("has records", len(records) >= 1)
if records:
    rec = records[0]
    check("model present", "model" in rec)
    check("total_tokens > 0", rec.get("total_tokens", 0) > 0)
    check("api_type == chat", rec.get("api_type") == "chat")
    check("request_id present", "request_id" in rec)
    check("created_at present", "created_at" in rec)
    print(f"  → tokens: prompt={rec.get('prompt_tokens')} completion={rec.get('completion_tokens')} total={rec.get('total_tokens')}")

# ============================================================
print()
print("=" * 60)
print("[TEST 2] 流式聊天 — AIUsage 自动保存")
print("=" * 60)
r = requests.post(
    f"{API}/chat/stream",
    json={"message": "今天天气怎么样"},
    headers=headers_a,
    stream=True,
)
check("HTTP 200", r.status_code == 200)
# consume stream
full = ""
for line in r.iter_lines(decode_unicode=True):
    if line and line.startswith("data: "):
        data_str = line[6:]
        if data_str == "[DONE]":
            break

r = requests.get(f"{API}/usage", headers=headers_a)
records = r.json()
check("has stream record", len(records) >= 1)

# find stream record
stream_recs = [r for r in records if r["api_type"] == "stream"]
check("stream record found", len(stream_recs) >= 1)
if stream_recs:
    s = stream_recs[0]
    check("api_type == stream", s["api_type"] == "stream")
    print(f"  → stream tokens: total={s.get('total_tokens')}")

# ============================================================
print()
print("=" * 60)
print("[TEST 3] 用户隔离统计 — user_b 看不到 user_a 的记录")
print("=" * 60)
r = requests.get(f"{API}/usage", headers=headers_b)
check("HTTP 200", r.status_code == 200)
records_b = r.json()
check("user_b has no records", len(records_b) == 0)

# ============================================================
print()
print("=" * 60)
print("[TEST 4] 原 /api/chat 不受影响")
print("=" * 60)
r = requests.post(f"{API}/chat", params={"message": "测试"}, headers=headers_a)
check("HTTP 200", r.status_code == 200)
j = r.json()
check("question/answer present", "question" in j and "answer" in j)

# ============================================================
print()
print("=" * 60)
print("[TEST 5] 无 token → 403")
print("=" * 60)
r = requests.get(f"{API}/usage")
check("HTTP 403/401", r.status_code in (401, 403))

print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
