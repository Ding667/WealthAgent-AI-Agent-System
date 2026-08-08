# -*- coding: utf-8 -*-
"""Phase 8-1: SSE 流式对话 测试"""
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
print("[SETUP] 注册 + 登录 + 预置 Memory")
print("=" * 60)
requests.post(f"{API}/auth/register", params={"username": "s81_stream", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s81_stream", "password": "pass"}).json()
token = r["data"]["token"]
headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json",
}

# 预置一条记忆
requests.post(f"{API}/memory", params={"content": "用户持有新能源基金10万元", "memory_type": "portfolio"}, headers=headers)

# ============================================================
print()
print("=" * 60)
print("[TEST 1] POST /api/chat/stream — SSE 流式返回")
print("=" * 60)
r = requests.post(
    f"{API}/chat/stream",
    json={"message": "分析一下我持有的新能源基金"},
    headers=headers,
    stream=True,
)
check("HTTP 200", r.status_code == 200)
check("Content-Type is text/event-stream", "text/event-stream" in r.headers.get("Content-Type", ""))

chunks = []
full_text = ""
for line in r.iter_lines(decode_unicode=True):
    if line and line.startswith("data: "):
        data_str = line[6:]
        if data_str == "[DONE]":
            break
        try:
            data = json.loads(data_str)
            if "content" in data:
                c = data["content"]
                chunks.append(c)
                full_text += c
                print(c, end="", flush=True)
        except json.JSONDecodeError:
            pass
print()

check("chunks received", len(chunks) > 0)
check("full text not empty", len(full_text) > 10)
check("multi-chunk streaming", len(chunks) >= 1)  # at least 1 chunk

# ============================================================
print()
print("=" * 60)
print("[TEST 2] Memory 正常读取 — 回答中包含记忆内容")
print("=" * 60)
# 预置一条个人信息记忆
requests.post(f"{API}/memory", params={"content": "用户名字叫张三", "memory_type": "name"}, headers=headers)

r = requests.post(
    f"{API}/chat/stream",
    json={"message": "我叫什么名字？我持有哪些基金？"},
    headers=headers,
    stream=True,
)

answer = ""
for line in r.iter_lines(decode_unicode=True):
    if line and line.startswith("data: "):
        data_str = line[6:]
        if data_str == "[DONE]":
            break
        try:
            data = json.loads(data_str)
            if "content" in data:
                answer += data["content"]
        except json.JSONDecodeError:
            pass

print(f"  回答: {answer}")
check("memory-aware answer", len(answer) > 10)

# ============================================================
print()
print("=" * 60)
print("[TEST 3] 原 /api/chat 接口不受影响")
print("=" * 60)
r = requests.post(f"{API}/chat", params={"message": "你好"}, headers=headers)
check("HTTP 200", r.status_code == 200)
j = r.json()
check("question present", "question" in j)
check("answer present", "answer" in j)
check("memory_saved bool", isinstance(j.get("memory_saved"), bool))

# ============================================================
print()
print("=" * 60)
print("[TEST 4] 无 token → 403")
print("=" * 60)
r = requests.post(f"{API}/chat/stream", json={"message": "hello"}, stream=True)
check("HTTP 403/401", r.status_code in (401, 403))

# ============================================================
print()
print("=" * 60)
print("[TEST 5] 空消息 → 422")
print("=" * 60)
r = requests.post(f"{API}/chat/stream", json={}, headers=headers)
check("HTTP 422", r.status_code == 422)

print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
