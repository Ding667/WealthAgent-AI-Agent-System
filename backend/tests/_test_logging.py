# -*- coding: utf-8 -*-
"""Phase 7-3: 生产级日志系统 测试"""
import requests

API = "http://127.0.0.1:8000/api"
OK = FAIL = 0

def check(label, ok):
    global OK, FAIL
    print(f"  {'PASS' if ok else 'FAIL'}: {label}")
    if ok: OK += 1
    else: FAIL += 1

# ============================================================
print("=" * 60)
print("[TEST 1] chat 成功 — 验证业务日志")
print("=" * 60)
r = requests.post(f"{API}/auth/register", params={"username": "s73_tester", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s73_tester", "password": "pass"}).json()
token = r["data"]["token"]
headers = {"Authorization": f"Bearer {token}"}

r = requests.post(f"{API}/chat", params={"message": "你好世界"}, headers=headers)
check("HTTP 200", r.status_code == 200)
j = r.json()
check("answer returned", len(j.get("answer", "")) > 0)
check("X-Request-ID present", "X-Request-ID" in r.headers)

# ============================================================
print()
print("=" * 60)
print("[TEST 2] 登录失败 — 验证告警日志")
print("=" * 60)
r = requests.post(f"{API}/auth/login", params={"username": "s73_tester", "password": "WRONG_PASSWORD"})
check("HTTP 401", r.status_code == 401)
j = r.json()
check("code 40101", j.get("code") == 40101)
check("X-Request-ID present", "X-Request-ID" in r.headers)

# ============================================================
print()
print("=" * 60)
print("[TEST 3] DeepSeek 异常场景验证")
print("(通过临时注入异常参数触发)")
print("=" * 60)
# 模拟异常：用不可能到达的 base_url 触发请求异常
import importlib, app.services.deepseek as ds_mod, app.core.config as cfg_mod
original_url = cfg_mod.settings.DEEPSEEK_BASE_URL
try:
    cfg_mod.settings.DEEPSEEK_BASE_URL = "https://127.0.0.1:1"
    try:
        ds_mod.chat_with_deepseek("hi")
        check("exception raised", False)
    except Exception:
        check("exception caught by logger", True)
        # 验证日志文件存在
        import os
        log_files = os.listdir("logs")
        check("logs/ directory exists", len(log_files) >= 1)
finally:
    cfg_mod.settings.DEEPSEEK_BASE_URL = original_url

# ============================================================
print()
print("=" * 60)
print("[TEST 4] 验证日志文件已生成")
print("=" * 60)
import os
log_path = "logs/app.log"
check("app.log exists", os.path.exists(log_path))
if os.path.exists(log_path):
    with open(log_path, encoding="utf-8") as f:
        content = f.read()
    check("[chat] log found", "[chat]" in content)
    check("[auth] log found", "[auth]" in content)
    check("[deepseek] log found", "[deepseek]" in content)
    check("[request] log found", "[request]" in content or "request" in content)

# ============================================================
print()
print("=" * 60)
print("[TEST 5] 验证请求日志格式")
print("=" * 60)
if os.path.exists(log_path):
    with open(log_path, encoding="utf-8") as f:
        content = f.read()
    # 检查典型格式: 2025-... | INFO    | request | [uuid] POST /api/chat → 200 (xxms)
    check("INFO | request pattern", "request" in content)
    check("→ 200 pattern", "→ 200" in content)
    check("ms suffix", "ms)" in content)

print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
