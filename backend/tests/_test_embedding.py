# -*- coding: utf-8 -*-
"""Phase 9-2: Embedding 向量生成 测试"""
import os
import sys
import tempfile
import requests
from sqlalchemy import create_engine, text

# ---- 配置 ----
API = "http://127.0.0.1:8000/api"
DB_URL = "postgresql+psycopg://postgres:123456@localhost:5432/wealth_agent"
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
requests.post(f"{API}/auth/register", params={"username": "s92_a", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s92_a", "password": "pass"}).json()
token_a = r["data"]["token"]
headers_a = {"Authorization": f"Bearer {token_a}"}

requests.post(f"{API}/auth/register", params={"username": "s92_b", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s92_b", "password": "pass"}).json()
token_b = r["data"]["token"]
headers_b = {"Authorization": f"Bearer {token_b}"}

print(f"  user_a token: {token_a[:20]}...")
print(f"  user_b token: {token_b[:20]}...")

# ============================================================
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

tmp_path = os.path.join(tempfile.gettempdir(), "test_embedding.txt")
with open(tmp_path, "w", encoding="utf-8") as f:
    f.write(test_content)

print(f"  测试文件: {tmp_path}")
print(f"  文件大小: {len(test_content)} 字符")

# ============================================================
print()
print("=" * 60)
print("[TEST 1] 上传 txt 文件 — 验证 embedding 生成")
print("=" * 60)

with open(tmp_path, "rb") as f:
    r = requests.post(
        f"{API}/documents/upload",
        files={"file": ("test_embedding.txt", f, "text/plain")},
        headers=headers_a,
    )
check("HTTP 200", r.status_code == 200)
data = r.json()
check("id present", "id" in data)
check("chunk_count > 0", data.get("chunk_count", 0) > 0)

doc_id = data["id"]
chunk_count = data["chunk_count"]
print(f"  → doc_id={doc_id} chunks={chunk_count}")

# ============================================================
print()
print("=" * 60)
print("[TEST 2] 查询 document_chunks — 验证 embedding 不为空 + 维度一致")
print("=" * 60)

engine = create_engine(DB_URL)
with engine.connect() as conn:
    rows = conn.execute(
        text("SELECT id, content, embedding FROM document_chunks WHERE document_id_fk = :did ORDER BY id"),
        {"did": doc_id},
    ).fetchall()

check("chunk rows match", len(rows) == chunk_count)

embedding_dims = []
for row in rows:
    chunk_id, content, emb = row
    check(f"chunk#{chunk_id} embedding not null", emb is not None)

    if emb is not None:
        dim = len(emb)
        embedding_dims.append(dim)
        check(f"chunk#{chunk_id} embedding dim={dim}", dim == 512)
        # 验证是有效 float 向量（非全零）
        non_zero = sum(1 for v in emb if abs(v) > 1e-8)
        check(f"chunk#{chunk_id} has non-zero values", non_zero > 0)
        print(f"    chunk#{chunk_id}: len(embedding)={dim}, non_zero={non_zero}, content_preview={content[:40]}...")

# 验证所有 chunk embedding 维度一致
if len(embedding_dims) > 1:
    all_same_dim = all(d == embedding_dims[0] for d in embedding_dims)
    check("all embeddings same dimension", all_same_dim)

# ============================================================
print()
print("=" * 60)
print("[TEST 3] embedding_service 独立验证 — batch_embedding")
print("=" * 60)

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app"))
# 模型已由服务器端下载缓存，设置离线模式避免重复网络请求
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
# 测试独立调用 embedding_service（此调用会触发模型首次加载）
from services.embedding_service import batch_embedding, create_embedding, get_embedding_dim

check("get_embedding_dim() == 512", get_embedding_dim() == 512)

# 单文本
vec = create_embedding("财富管理测试")
check("single embedding dim=512", len(vec) == 512)
check("single embedding has values", sum(1 for v in vec if abs(v) > 1e-8) > 0)

# 批量
texts = ["财富管理概述", "投资策略分析", "风险控制方法"]
vecs = batch_embedding(texts)
check("batch count match", len(vecs) == 3)
for i, v in enumerate(vecs):
    check(f"batch[{i}] dim=512", len(v) == 512)

print(f"  → embedding_service 工作正常，模型加载成功")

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
print("[TEST 5] user_a 可正常查询自己的文档")
print("=" * 60)

r = requests.get(f"{API}/documents", headers=headers_a)
check("HTTP 200", r.status_code == 200)
docs_a = r.json()
check("user_a has documents", len(docs_a) >= 1)
# 验证最新文档的 chunk_count 与之前一致
latest = docs_a[0]
check("chunk_count preserved", latest["chunk_count"] == chunk_count)
print(f"  → user_a 共 {len(docs_a)} 篇文档")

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
