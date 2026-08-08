# -*- coding: utf-8 -*-
"""Phase 9-4: RAG 接入 Chat 测试"""
import os
import tempfile
import requests

API = "http://127.0.0.1:8000/api"
OK = FAIL = 0


def check(label, ok, detail=""):
    global OK, FAIL
    mark = "PASS" if ok else "FAIL"
    print(f"  {mark}: {label}")
    if detail:
        print(f"    → {detail}")
    if ok:
        OK += 1
    else:
        FAIL += 1


# ============================================================
print("=" * 60)
print("[SETUP] 创建两个用户: user_a, user_b")
print("=" * 60)
requests.post(f"{API}/auth/register", params={"username": "s94_a", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s94_a", "password": "pass"}).json()
token_a = r["data"]["token"]
headers_a = {"Authorization": f"Bearer {token_a}"}

requests.post(f"{API}/auth/register", params={"username": "s94_b", "password": "pass"})
r = requests.post(f"{API}/auth/login", params={"username": "s94_b", "password": "pass"}).json()
token_b = r["data"]["token"]
headers_b = {"Authorization": f"Bearer {token_b}"}

# ============================================================
print()
print("=" * 60)
print("[SETUP] user_a 上传基金知识文档")
print("=" * 60)

fund_knowledge = """新能源基金投资指南

新能源基金主要投资于光伏、风电、储能等清洁能源产业链。
光伏产业是新能源基金的核心配置方向，包括硅料、硅片、电池片和组件等环节。

新能源汽车产业链也是重要投资领域，涵盖动力电池、驱动电机和电控系统。
锂电池是新能源汽车的核心部件。

债券基金主要投资于国债、企业债和可转债等固定收益类资产。
债券基金风险较低，适合保守型投资者。

指数基金跟踪特定指数，如沪深300、中证500等。
指数基金管理费用低，适合定投策略。
"""

tmp_path = os.path.join(tempfile.gettempdir(), "s94_fund.txt")
with open(tmp_path, "w", encoding="utf-8") as f:
    f.write(fund_knowledge)

with open(tmp_path, "rb") as f:
    r = requests.post(
        f"{API}/documents/upload",
        files={"file": ("fund_knowledge.txt", f, "text/plain")},
        headers=headers_a,
    )
check("upload HTTP 200", r.status_code == 200, f"chunks={r.json().get('chunk_count')}")

# ============================================================
print()
print("=" * 60)
print("[TEST 1] RAG 知识库问答 — AI 应引用知识库内容")
print("=" * 60)

r = requests.post(f"{API}/chat", params={"message": "新能源基金投资方向是什么？"}, headers=headers_a)
check("chat HTTP 200", r.status_code == 200)
data = r.json()
answer = data.get("answer", "")
question = data.get("question", "")

check("answer present", len(answer) > 20, f"len={len(answer)}")

# 验证 AI 回答引用了知识库中的关键词
keywords_rag = ["光伏", "新能源", "清洁能源"]
matched_keywords = [kw for kw in keywords_rag if kw in answer]
check(
    f"answer references knowledge ({','.join(matched_keywords)})",
    len(matched_keywords) >= 1,
    f"answer preview: {answer[:100]}...",
)

print(f"  → Q: {question}")
print(f"  → A: {answer[:120]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 1b] 无关问题 — AI 应正常回答，不受知识库干扰")
print("=" * 60)

r = requests.post(f"{API}/chat", params={"message": "今天天气怎么样？"}, headers=headers_a)
check("chat HTTP 200", r.status_code == 200)
data2 = r.json()
answer2 = data2.get("answer", "")
check("answer present", len(answer2) > 10, f"len={len(answer2)}")
print(f"  → A: {answer2[:100]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 2] Memory + RAG 融合 — 同时考虑用户偏好和知识")
print("=" * 60)

# 先存入用户 Memory：风险偏好低
r = requests.post(
    f"{API}/chat",
    params={"message": "我的风险偏好是保守型，不喜欢高风险投资"},
    headers=headers_a,
)
check("memory save triggered", r.status_code == 200)
# 验证 memory 已保存
r = requests.get(f"{API}/memory", headers=headers_a)
check("memory query OK", r.status_code == 200)
memories = r.json()
print(f"  → user_a memories: {len(memories)} records")

# 提问需要融合 Memory + 知识库
r = requests.post(
    f"{API}/chat",
    params={"message": "推荐什么基金？"},
    headers=headers_a,
)
check("chat HTTP 200", r.status_code == 200)
data3 = r.json()
answer3 = data3.get("answer", "")

check("answer present", len(answer3) > 20, f"len={len(answer3)}")
# 回答应该同时考虑：风险偏好(保守) + 知识库(债券基金风险低)
has_risk_ref = "保守" in answer3 or "低风险" in answer3 or "风险" in answer3
has_fund_ref = "债券" in answer3 or "指数" in answer3 or "基金" in answer3
check("answer considers risk preference", has_risk_ref, f"preview: {answer3[:100]}...")
check("answer uses knowledge base", has_fund_ref, f"preview: {answer3[:100]}...")
print(f"  → Q: 推荐什么基金？")
print(f"  → A: {answer3[:150]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 3] 用户隔离 — user_b 不能引用 user_a 的知识")
print("=" * 60)

# user_b 没有上传文档，也没有 memory
r = requests.post(
    f"{API}/chat",
    params={"message": "新能源基金投资方向是什么？"},
    headers=headers_b,
)
check("chat HTTP 200", r.status_code == 200)
data_b = r.json()
answer_b = data_b.get("answer", "")

check("answer present", len(answer_b) > 10, f"len={len(answer_b)}")
# user_b 没有知识库，回答不应包含 user_a 特定的知识内容
# 但 DeepSeek 本身有通用知识，所以可能仍然提到"新能源"
# 关键验证：回答不应引用具体的知识库内容（如"根据知识库"）
has_knowledge_ref = "知识库" in answer_b or "根据参考" in answer_b or "根据知识" in answer_b
check(
    "user_b answer does NOT reference user_a knowledge",
    not has_knowledge_ref,
    f"A: {answer_b[:100]}...",
)
print(f"  → user_b A: {answer_b[:120]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 4] 流式聊天 — SSE 也注入 RAG 上下文")
print("=" * 60)

r = requests.post(
    f"{API}/chat/stream",
    json={"message": "光伏产业包括什么？"},
    headers=headers_a,
    stream=True,
)
check("stream HTTP 200", r.status_code == 200)

full_stream = ""
for line in r.iter_lines(decode_unicode=True):
    if line and line.startswith("data: "):
        data_str = line[6:]
        if data_str == "[DONE]":
            break
        import json
        try:
            chunk_data = json.loads(data_str)
            if "content" in chunk_data:
                full_stream += chunk_data["content"]
        except Exception:
            pass

check("stream has content", len(full_stream) > 20, f"len={len(full_stream)}")
stream_keywords = ["硅料", "硅片", "电池片", "光伏"]
stream_matched = [kw for kw in stream_keywords if kw in full_stream]
check(
    f"stream references knowledge ({','.join(stream_matched)})",
    len(stream_matched) >= 1,
    f"stream: {full_stream[:100]}...",
)
print(f"  → stream content: {full_stream[:120]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 5] Token 统计 — RAG 对话仍正确记录 usage")
print("=" * 60)

r = requests.get(f"{API}/usage", headers=headers_a)
check("usage HTTP 200", r.status_code == 200)
usage_records = r.json()
check("usage records exist", len(usage_records) >= 1)
if usage_records:
    recent = usage_records[0]
    check("usage has tokens", recent.get("total_tokens", 0) > 0)
    print(f"  → latest usage: total={recent.get('total_tokens')} type={recent.get('api_type')}")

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
