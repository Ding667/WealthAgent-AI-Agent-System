# -*- coding: utf-8 -*-
"""Phase 9-3: Vector Search 向量检索 测试"""
import os
import sys
import tempfile
import requests

# 确保 services 可导入
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app"))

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
requests.post(f"{API}/auth/register", params={"username": "s93_a", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s93_a", "password": "pass"}).json()
token_a = r["data"]["token"]
headers_a = {"Authorization": f"Bearer {token_a}"}

requests.post(f"{API}/auth/register", params={"username": "s93_b", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s93_b", "password": "pass"}).json()
token_b = r["data"]["token"]
headers_b = {"Authorization": f"Bearer {token_b}"}

# 获取 user_id（用于直接调用 service）
r = requests.get(f"{API}/usage", headers=headers_a)
user_a_id = None  # 通过 auth 获取

# ============================================================
print()
print("=" * 60)
print("[SETUP] user_a 上传基金知识文档")
print("=" * 60)

fund_knowledge = """新能源基金投资指南

新能源基金主要投资于光伏、风电、储能等清洁能源产业链。
光伏产业是新能源基金的核心配置方向，包括硅料、硅片、电池片和组件等环节。

新能源汽车产业链也是重要投资领域，涵盖动力电池、驱动电机和电控系统。
锂电池是新能源汽车的核心部件，正极材料、负极材料、电解液和隔膜是四大关键材料。

传统能源基金则主要投资于石油、天然气和煤炭等传统化石能源。
两者投资逻辑差异较大，新能源基金更注重技术创新和产业升级。

医药基金专注于生物制药、医疗器械和医疗服务等领域。
与新能源基金没有直接关联。
"""

tmp_path = os.path.join(tempfile.gettempdir(), "fund_knowledge.txt")
with open(tmp_path, "w", encoding="utf-8") as f:
    f.write(fund_knowledge)

with open(tmp_path, "rb") as f:
    r = requests.post(
        f"{API}/documents/upload",
        files={"file": ("fund_knowledge.txt", f, "text/plain")},
        headers=headers_a,
    )
check("upload HTTP 200", r.status_code == 200)
print(f"  → uploaded: {r.json().get('chunk_count')} chunks")

# ============================================================
# 获取 user_a 的 user_id（从 login response）
r = requests.post(f"{API}/auth/login", params={"username": "s93_a", "password": "pass"}).json()
# 解析 token 获取 user_id 或直接用 API 获取
# 我们通过 usage API 间接获取 user_id 特征
# 实际上直接用 services 不需要 user_id，但从测试角度需要知道

print()
print("=" * 60)
print("[TEST 1] 语义搜索: '新能源投资方向' → 应返回相关 chunk")
print("=" * 60)

from services.vector_service import similarity_search

# 由于 API 没有 user_id 返回，我们用一种间接方法获取：
# 方法是查询 documents 列表，或直接从 DB 查。
# 更简单：我们直接测试服务，假定 user_id 已知（从前面的 login 中推导）
# 通过在 register/login 流程中我们已经知道用户存在，直接用 ID 查找
from app.db.database import SessionLocal
from app.db.models import User

db = SessionLocal()
try:
    ua = db.query(User).filter(User.username == "s93_a").first()
    ub = db.query(User).filter(User.username == "s93_b").first()
    user_a_id = ua.id
    user_b_id = ub.id
finally:
    db.close()

print(f"  user_a_id={user_a_id}, user_b_id={user_b_id}")

# --- 执行语义搜索 ---
results = similarity_search(user_id=user_a_id, query="新能源投资方向", top_k=5)

check("search returned results", len(results) > 0)

if results:
    # 打印所有结果
    print(f"  → 返回 {len(results)} 条结果:")
    for i, r in enumerate(results):
        print(f"    [{i+1}] score={r['score']:.4f} | {r['content'][:50]}...")
        check(f"result[{i}] has score", "score" in r and r["score"] > 0)
        check(f"result[{i}] has content", len(r["content"]) > 0)
        check(f"result[{i}] has document_id", r.get("document_id") is not None)
        check(f"result[{i}] has chunk_id", r.get("chunk_id") is not None)

    # 验证第1条结果与"新能源"相关
    top_content = results[0]["content"]
    top_score = results[0]["score"]
    # 关键词匹配检查：应包含"新能源"或"光伏"
    keyword_match = "新能源" in top_content or "光伏" in top_content
    check("top result relevant (新能源/光伏)", keyword_match)
    check("top score > 0.5", top_score > 0.5)
    print(f"  → top score={top_score:.4f}")

# ============================================================
print()
print("=" * 60)
print("[TEST 2] 语义搜索: '医药健康' → 低相关但仍有 chunk 返回")
print("=" * 60)

results2 = similarity_search(user_id=user_a_id, query="医药健康创新药", top_k=3)
check("search returned results", len(results2) > 0)
if results2:
    # 医药相关度应低于新能源
    medical_score = results2[0]["score"]
    # 包含"医药"的 chunk 应该排在第一
    print(f"  → top score={medical_score:.4f}, content={results2[0]['content'][:60]}...")
    check("return type is list", isinstance(results2, list))

# ============================================================
print()
print("=" * 60)
print("[TEST 3] 用户隔离 — user_b 搜索不到 user_a 的知识")
print("=" * 60)

results_b = similarity_search(user_id=user_b_id, query="新能源投资方向", top_k=5)
check("user_b returns empty", len(results_b) == 0)
print(f"  → user_b 搜索结果: {len(results_b)} 条（预期 0）")

# 让 user_b 上传自己的文档
short_content = """传统能源投资分析

传统能源包括石油、天然气和煤炭。这些能源是工业发展的基础。
石油价格受地缘政治影响较大，天然气是清洁化石能源，煤炭在中国能源结构中占比仍高。
"""

with open(tmp_path, "w", encoding="utf-8") as f:
    f.write(short_content)

with open(tmp_path, "rb") as f:
    r = requests.post(
        f"{API}/documents/upload",
        files={"file": ("traditional_energy.txt", f, "text/plain")},
        headers=headers_b,
    )
check("user_b upload HTTP 200", r.status_code == 200)

# user_b 搜索自己的文档
results_b2 = similarity_search(user_id=user_b_id, query="传统能源", top_k=5)
check("user_b can search own docs", len(results_b2) > 0)
if results_b2:
    # 验证不包含 user_a 的内容
    no_cross = all("医药" not in r["content"] for r in results_b2)
    # 更精确的验证：检查返回的内容是 user_b 的（包含"传统"或"石油"或"煤炭"）
    is_user_b = any("传统" in r["content"] or "石油" in r["content"] or "煤炭" in r["content"]
                    for r in results_b2)
    check("user_b results contain own content", is_user_b)
    print(f"  → user_b 搜索'传统能源': {len(results_b2)} 条, top_score={results_b2[0]['score']:.4f}")

# ============================================================
print()
print("=" * 60)
print("[TEST 4] Top-K — 返回数量 <= 5, score 存在")
print("=" * 60)

# user_a 再搜索（已有多条 chunk）
results_k3 = similarity_search(user_id=user_a_id, query="投资", top_k=3)
check("top_k=3 returns <=3", len(results_k3) <= 3)

results_k5 = similarity_search(user_id=user_a_id, query="基金", top_k=5)
check("top_k=5 returns <=5", len(results_k5) <= 5)

# 验证 score 降序排列
if len(results_k5) >= 2:
    scores_sorted = all(
        results_k5[i]["score"] >= results_k5[i + 1]["score"]
        for i in range(len(results_k5) - 1)
    )
    check("scores sorted descending", scores_sorted)

# 验证所有结果都有 score
if results_k5:
    all_have_score = all("score" in r and isinstance(r["score"], float) for r in results_k5)
    check("all results have float score", all_have_score)

print(f"  → top_k=3: {len(results_k3)} results, top_k=5: {len(results_k5)} results")

# ============================================================
print()
print("=" * 60)
print("[TEST 5] 无文档用户 → 返回空列表")
print("=" * 60)

# 创建一个全新用户
requests.post(f"{API}/auth/register", params={"username": "s93_empty", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s93_empty", "password": "pass"}).json()

db = SessionLocal()
try:
    ue = db.query(User).filter(User.username == "s93_empty").first()
    empty_id = ue.id if ue else None
finally:
    db.close()

if empty_id:
    results_e = similarity_search(user_id=empty_id, query="投资", top_k=5)
    check("empty user returns []", results_e == [])
    print(f"  → empty user search: {len(results_e)} results")

# ============================================================
# 清理
try:
    os.remove(tmp_path)
except Exception:
    pass

print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
