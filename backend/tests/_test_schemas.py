# -*- coding: utf-8 -*-
"""Phase 7-1: schemas 层测试"""
import requests

API = "http://127.0.0.1:8000/api"
OK = FAIL = 0

def check(label, ok):
    global OK, FAIL
    print(f"  {'PASS' if ok else 'FAIL'}: {label}")
    if ok: OK += 1
    else: FAIL += 1

# === prepare: register + login ===
print("=" * 60)
print("[SETUP] Register + Login")
r = requests.post(f"{API}/auth/register", params={"username": "s7user", "password": "pass"}).json()
uid = r.get("id")
r = requests.post(f"{API}/auth/login", params={"username": "s7user", "password": "pass"}).json()
token = r["token"]
headers = {"Authorization": f"Bearer {token}"}

# 1. chat
print()
print("=" * 60)
print("[TEST 1] POST /api/chat (JWT)")
r = requests.post(f"{API}/chat", params={"message": "I am Zhang San"}, headers=headers).json()
check("question present", "question" in r)
check("answer present", "answer" in r)
check("memory_saved bool", isinstance(r.get("memory_saved"), bool))
check("memory_status", isinstance(r.get("memory_status"), str))

# 2. memory GET
print()
print("=" * 60)
print("[TEST 2] GET /api/memory (JWT)")
r = requests.get(f"{API}/memory", headers=headers).json()
check("list returned", isinstance(r, list))
check("has records", len(r) >= 1)
if r:
    m = r[0]
    check("id int", isinstance(m.get("id"), int))
    check("user_id int", isinstance(m.get("user_id"), int))
    check("content str", isinstance(m.get("content"), str))
    check("memory_type str", isinstance(m.get("memory_type"), str))
    check("created_at present", "created_at" in m)

# 3. memory POST
print()
print("=" * 60)
print("[TEST 3] POST /api/memory (JWT)")
r = requests.post(f"{API}/memory", params={"content": "test"}, headers=headers).json()
check("message present", "message" in r)
check("status present", "status" in r)

# 4. history
print()
print("=" * 60)
print("[TEST 4] GET /api/history (JWT)")
r = requests.get(f"{API}/history", headers=headers).json()
check("list returned", isinstance(r, list))
check("has records", len(r) >= 1)
if r:
    h = r[0]
    check("id int", isinstance(h.get("id"), int))
    check("user_id_fk int", isinstance(h.get("user_id_fk"), int))
    check("message str", isinstance(h.get("message"), str))
    check("answer str", isinstance(h.get("answer"), str))
    check("created_at present", "created_at" in h)

# 5. users
print()
print("=" * 60)
print("[TEST 5] GET /api/users")
r = requests.get(f"{API}/users").json()
check("list returned", isinstance(r, list))
check("has users", len(r) >= 1)
if r:
    u = r[0]
    check("id int", isinstance(u.get("id"), int))
    check("username str", isinstance(u.get("username"), str))
    check("created_at present", "created_at" in u)

# 6. No ORM exposure check
print()
print("=" * 60)
print("[TEST 6] No raw ORM in responses")
r = requests.get(f"{API}/history", headers=headers).json()
check("no _sa_instance_state", "_sa_instance_state" not in str(r))

# 7. 401 without token
print()
print("=" * 60)
print("[TEST 7] Security: no token = 403")
r = requests.post(f"{API}/chat", params={"message": "hello"})
check("403/401", r.status_code in (401, 403))

print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
