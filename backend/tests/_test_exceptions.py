# -*- coding: utf-8 -*-
"""Phase 7-2: 统一异常处理与响应格式 测试"""
import requests

API = "http://127.0.0.1:8000/api"
OK = FAIL = 0

def check(label, ok):
    global OK, FAIL
    print(f"  {'PASS' if ok else 'FAIL'}: {label}")
    if ok: OK += 1
    else: FAIL += 1

def has_wrapper(r, label="ApiResponse wrapper"):
    """检查响应是否包含 {code, message, data} 包装。"""
    j = r.json() if isinstance(r, requests.Response) else r
    has_code = "code" in j
    has_msg = "message" in j
    has_data = "data" in j
    check(f"{label}: code present", has_code)
    check(f"{label}: message present", has_msg)
    check(f"{label}: data present", has_data)
    return has_code and has_msg and has_data

# ============================================================
print("=" * 60)
print("[TEST 1] 注册新用户 (success)")
print("=" * 60)
r = requests.post(f"{API}/auth/register", params={"username": "s72_user1", "password": "pass123"})
check("HTTP 200", r.status_code == 200)
has_wrapper(r, "register success")
j = r.json()
check("code == 200", j.get("code") == 200)
check("message == ok", j.get("message") == "ok")
check("data.id present", j.get("data", {}).get("id") is not None)

# ============================================================
print()
print("=" * 60)
print("[TEST 2] 重复用户 (BusinessException → 409)")
print("=" * 60)
r = requests.post(f"{API}/auth/register", params={"username": "s72_user1", "password": "pass123"})
check("HTTP 409", r.status_code == 409)
has_wrapper(r, "duplicate error")
j = r.json()
check("code == 40901", j.get("code") == 40901)
check("message", "username already exists" in j.get("message", ""))
check("data is null", j.get("data") is None)

# ============================================================
print()
print("=" * 60)
print("[TEST 3] 登录成功")
print("=" * 60)
r = requests.post(f"{API}/auth/login", params={"username": "s72_user1", "password": "pass123"})
check("HTTP 200", r.status_code == 200)
has_wrapper(r, "login success")
j = r.json()
check("code == 200", j.get("code") == 200)
check("token present", j.get("data", {}).get("token") is not None)
token = j["data"]["token"]
headers = {"Authorization": f"Bearer {token}"}

# ============================================================
print()
print("=" * 60)
print("[TEST 4] 错误密码 (BusinessException → 401)")
print("=" * 60)
r = requests.post(f"{API}/auth/login", params={"username": "s72_user1", "password": "wrongpass"})
check("HTTP 401", r.status_code == 401)
has_wrapper(r, "bad password")
j = r.json()
check("code == 40101", j.get("code") == 40101)
check("data is null", j.get("data") is None)

# ============================================================
print()
print("=" * 60)
print("[TEST 5] 不存在用户 (BusinessException → 404)")
print("=" * 60)
r = requests.get(f"{API}/users/99999")
check("HTTP 404", r.status_code == 404)
has_wrapper(r, "user not found")
j = r.json()
check("code == 40401", j.get("code") == 40401)
check("message", "user not found" in j.get("message", ""))

# ============================================================
print()
print("=" * 60)
print("[TEST 6] 不存在 memory (BusinessException → 404)")
print("=" * 60)
r = requests.delete(f"{API}/memory/99999", headers=headers)
check("HTTP 404", r.status_code == 404)
has_wrapper(r, "memory not found")
j = r.json()
check("code == 40401", j.get("code") == 40401)
check("message", "memory not found" in j.get("message", ""))

# ============================================================
print()
print("=" * 60)
print("[TEST 7] 无 token → 403 (HTTPException → 统一格式)")
print("=" * 60)
r = requests.post(f"{API}/chat", params={"message": "hello"})
check("HTTP 403", r.status_code == 403)
has_wrapper(r, "no token")
j = r.json()
check("code == 403", j.get("code") == 403)

# ============================================================
print()
print("=" * 60)
print("[TEST 8] 验证现有接口（chat）仍正常工作")
print("=" * 60)
r = requests.post(f"{API}/chat", params={"message": "你好"}, headers=headers)
check("HTTP 200", r.status_code == 200)
j = r.json()
check("question present", "question" in j)
check("answer present", "answer" in j)

# ============================================================
print()
print("=" * 60)
print("[TEST 9] 验证现有接口（history）仍正常工作")
print("=" * 60)
r = requests.get(f"{API}/history", headers=headers)
check("HTTP 200", r.status_code == 200)
check("list returned", isinstance(r.json(), list))

print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
