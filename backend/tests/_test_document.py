# -*- coding: utf-8 -*-
"""Phase 9-1: 文档管理 测试"""
import requests
import tempfile
import os

API = "http://127.0.0.1:8000/api"
OK = FAIL = 0


def check(label, ok):
    global OK, FAIL
    print(f"  {'PASS' if ok else 'FAIL'}: {label}")
    if ok:
        OK += 1
    else:
        FAIL += 1


# ============================================================
print("=" * 60)
print("[SETUP] 创建两个用户: user_a, user_b")
print("=" * 60)
# user_a
requests.post(f"{API}/auth/register", params={"username": "s91_a", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s91_a", "password": "pass"}).json()
token_a = r["data"]["token"]
headers_a = {"Authorization": f"Bearer {token_a}"}

# user_b
requests.post(f"{API}/auth/register", params={"username": "s91_b", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s91_b", "password": "pass"}).json()
token_b = r["data"]["token"]
headers_b = {"Authorization": f"Bearer {token_b}"}

# ============================================================
# 创建临时 txt 文件用于上传
print()
print("=" * 60)
print("[SETUP] 创建测试用 .txt 文件")
print("=" * 60)

test_content = """财富管理概述

财富管理是指以客户为中心，设计全面的财务规划，通过一系列金融产品和服务的组合，
满足客户在不同人生阶段的财务需求，实现财富的保值、增值和传承。

财富管理师的角色

财富管理师不仅是金融产品的销售者，更是客户财务健康的守护者。
他们需要了解客户的财务状况、风险偏好、投资期限和目标，
为客户量身定制个性化的投资组合方案。

投资策略

长期投资是财富管理的核心理念。通过分散投资降低风险，
利用复利效应实现资产的稳健增长。建议客户保持耐心，
避免追涨杀跌，坚持定期定额投资策略。

风险控制

风险管理是财富管理的重要组成部分。需要根据客户的风险承受能力，
配置不同比例的权益类和固收类资产，定期进行再平衡，
确保投资组合始终符合客户的风险偏好和目标。
"""

# 写入临时文件
tmp_path = os.path.join(tempfile.gettempdir(), "test_wealth_knowledge.txt")
with open(tmp_path, "w", encoding="utf-8") as f:
    f.write(test_content)

print(f"  测试文件已创建: {tmp_path}")
print(f"  文件大小: {len(test_content)} 字符")

# ============================================================
print()
print("=" * 60)
print("[TEST 1] 上传 txt 文件 — POST /api/documents/upload")
print("=" * 60)

with open(tmp_path, "rb") as f:
    r = requests.post(
        f"{API}/documents/upload",
        files={"file": ("test_wealth_knowledge.txt", f, "text/plain")},
        headers=headers_a,
    )
check("HTTP 200", r.status_code == 200)
data = r.json()
check("id present", "id" in data)
check("filename correct", data.get("filename") == "test_wealth_knowledge.txt")
check("file_type == txt", data.get("file_type") == "txt")
check("status == active", data.get("status") == "active")
check("created_at present", "created_at" in data)
check("chunk_count > 0", data.get("chunk_count", 0) > 0)
print(f"  → id={data.get('id')} filename={data.get('filename')} chunks={data.get('chunk_count')}")

doc_a_id = data["id"]
doc_a_chunks = data["chunk_count"]

# ============================================================
print()
print("=" * 60)
print("[TEST 2] 上传另一个文件 — 验证多次上传")
print("=" * 60)

short_content = "这是一篇简短的文章，只有一段内容，用于测试短文本分块。财富管理需要专业知识。"

with open(tmp_path, "w", encoding="utf-8") as f:
    f.write(short_content)

with open(tmp_path, "rb") as f:
    r = requests.post(
        f"{API}/documents/upload",
        files={"file": ("short_article.txt", f, "text/plain")},
        headers=headers_a,
    )
check("HTTP 200", r.status_code == 200)
data2 = r.json()
check("filename == short_article.txt", data2.get("filename") == "short_article.txt")
print(f"  → id={data2.get('id')} chunks={data2.get('chunk_count')}")

# ============================================================
print()
print("=" * 60)
print("[TEST 3] 查询文档列表 — GET /api/documents")
print("=" * 60)

r = requests.get(f"{API}/documents", headers=headers_a)
check("HTTP 200", r.status_code == 200)
docs = r.json()
check("user_a has documents", len(docs) >= 2)
check("sorted by created_at desc", docs[0]["id"] >= docs[-1]["id"])
print(f"  → user_a 共 {len(docs)} 篇文档")

# ============================================================
print()
print("=" * 60)
print("[TEST 4] 用户隔离 — user_b 看不到 user_a 的文档")
print("=" * 60)

r = requests.get(f"{API}/documents", headers=headers_b)
check("HTTP 200", r.status_code == 200)
docs_b = r.json()
check("user_b has no documents", len(docs_b) == 0)
print(f"  → user_b 共 {len(docs_b)} 篇文档（预期 0）")

# ============================================================
print()
print("=" * 60)
print("[TEST 5] 无 token → 403/401")
print("=" * 60)

r = requests.get(f"{API}/documents")
check("HTTP 401", r.status_code in (401, 403))

r = requests.post(f"{API}/documents/upload")
check("HTTP 401 (upload)", r.status_code in (401, 403))

# ============================================================
# 清理临时文件
try:
    os.remove(tmp_path)
except Exception:
    pass

print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
