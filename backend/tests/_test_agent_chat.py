# -*- coding: utf-8 -*-
"""Phase 10-2: Agent + RAG 融合 Chat 测试"""
import os
import sys
import json
import tempfile
import requests

# 确保 backend 在 sys.path 中（供直接调用 agent 时使用）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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
print("[SETUP] 创建测试用户 + 上传知识库")
print("=" * 60)

r = requests.post(f"{API}/auth/register", params={"username": "s102_a", "password": "pass"})
r = requests.post(f"{API}/auth/login",    params={"username": "s102_a", "password": "pass"}).json()
token = r["data"]["token"]
headers = {"Authorization": f"Bearer {token}"}

# 上传知识文档
tmp_path = os.path.join(tempfile.gettempdir(), "s102_agent.txt")
with open(tmp_path, "w", encoding="utf-8") as f:
    f.write("新能源基金主要投资光伏和风电产业。光伏产业包括硅料、硅片、电池片。\n债券基金风险较低，投资国债和企业债。适合保守型投资者。\n")

with open(tmp_path, "rb") as f:
    r = requests.post(f"{API}/documents/upload",
                      files={"file": ("agent_kb.txt", f, "text/plain")},
                      headers=headers)
check("upload KB OK", r.status_code == 200, f"chunks={r.json().get('chunk_count')}")

# ============================================================
print()
print("=" * 60)
print("[TEST 1] Agent Tool 调用 via Chat API — 基金风险")
print("=" * 60)

r = requests.post(f"{API}/chat", params={"message": "新能源基金风险如何？"}, headers=headers)
check("chat HTTP 200", r.status_code == 200)
data = r.json()
answer = data.get("answer", "")
check("answer present", len(answer) > 30, f"len={len(answer)}")

# 验证回答引用了工具返回的风险数据
has_risk = any(kw in answer for kw in ["回撤", "波动", "中高风险", "夏普", "beta", "Beta"])
check("answer contains risk analysis", has_risk, f"preview: {answer[:100]}...")

print(f"  -> Q: 新能源基金风险如何？")
print(f"  -> A: {answer[:200]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 2] Agent Tool 调用 via Chat API — 收益计算")
print("=" * 60)

r = requests.post(f"{API}/chat", params={"message": "计算本金10万收益8%"}, headers=headers)
check("chat HTTP 200", r.status_code == 200)
data2 = r.json()
answer2 = data2.get("answer", "")
check("answer present", len(answer2) > 20, f"len={len(answer2)}")

# 验证计算结果
has_calc = "8000" in answer2 or "8,000" in answer2 or "108000" in answer2 or "108,000" in answer2
check("answer contains calculation result", has_calc, f"preview: {answer2[:100]}...")

print(f"  -> Q: 计算本金10万收益8%")
print(f"  -> A: {answer2[:200]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 3] RAG + Tool 融合 — 知识库 + 工具同时生效")
print("=" * 60)

# 先确认 user_a 有存储的 memory（偏好信息）
r = requests.post(f"{API}/chat", params={"message": "我喜欢低风险投资"}, headers=headers)
check("memory save triggered", r.status_code == 200)

# 查询基金，应同时使用 RAG（知识库有债券基金信息）和工具
r = requests.post(f"{API}/chat", params={"message": "推荐低风险基金"}, headers=headers)
check("chat HTTP 200", r.status_code == 200)
data3 = r.json()
answer3 = data3.get("answer", "")
check("answer present", len(answer3) > 20, f"len={len(answer3)}")

# 应体现：知识库（债券基金风险低）+ 工具查询（get_fund_info）
has_kb = "债券" in answer3 or "企业债" in answer3 or "国债" in answer3
has_tool_or_fund = "债券型" in answer3 or "李经理" in answer3 or "管理费" in answer3 or "净值" in answer3
check("answer references knowledge base", has_kb, f"preview: {answer3[:100]}...")
check("answer uses tool result", has_tool_or_fund, f"preview: {answer3[:100]}...")

print(f"  -> Q: 推荐低风险基金")
print(f"  -> A: {answer3[:200]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 4] 普通聊天 via Agent — 不误调工具")
print("=" * 60)

r = requests.post(f"{API}/chat", params={"message": "你好"}, headers=headers)
check("chat HTTP 200", r.status_code == 200)
data4 = r.json()
answer4 = data4.get("answer", "")
check("answer present", len(answer4) > 5, f"len={len(answer4)}")

# 普通聊天不应有"工具返回"的特征关键词
not_tool_answer = "get_fund_info" not in answer4 and "analyze_risk" not in answer4
check("answer is natural, not tool-like", not_tool_answer, f"preview: {answer4[:80]}...")

print(f"  -> Q: 你好")
print(f"  -> A: {answer4[:120]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 5] Memory 提取仍正常工作")
print("=" * 60)

r = requests.get(f"{API}/memory", headers=headers)
check("memory HTTP 200", r.status_code == 200)
memories = r.json()
check("memory records exist", len(memories) > 0, f"count={len(memories)}")
for m in memories:
    print(f"  -> {m}")

# ============================================================
print()
print("=" * 60)
print("[TEST 6] Token 统计 — Agent 模式仍记录 usage")
print("=" * 60)

r = requests.get(f"{API}/usage", headers=headers)
check("usage HTTP 200", r.status_code == 200)
usage_records = r.json()
check("usage records exist", len(usage_records) >= 1)
if usage_records:
    recent = usage_records[0]
    check("usage has tokens", recent.get("total_tokens", 0) > 0,
          f"total={recent.get('total_tokens')} type={recent.get('api_type')}")
    print(f"  -> latest usage: total={recent.get('total_tokens')} type={recent.get('api_type')}")

# ============================================================
print()
print("=" * 60)
print("[TEST 7] SSE 流式 — Agent 模式输出")
print("=" * 60)

r = requests.post(f"{API}/chat/stream", json={"message": "债券基金风险"}, headers=headers, stream=True)
check("stream HTTP 200", r.status_code == 200)

full_stream = ""
for line in r.iter_lines(decode_unicode=True):
    if line and line.startswith("data: "):
        data_str = line[6:]
        if data_str == "[DONE]":
            break
        try:
            chunk_data = json.loads(data_str)
            if "content" in chunk_data:
                full_stream += chunk_data["content"]
        except Exception:
            pass

check("stream has content", len(full_stream) > 20, f"len={len(full_stream)}")
has_risk_stream = "低风险" in full_stream or "回撤" in full_stream or "波动" in full_stream
check("stream references risk analysis", has_risk_stream, f"preview: {full_stream[:100]}...")
print(f"  -> stream: {full_stream[:150]}...")

# ============================================================
print()
print("=" * 60)
print("[TEST 8] agent_loop 向后兼容 — 不传 RAG 仍可用")
print("=" * 60)

from app.services.agent_service import agent_loop

result = agent_loop(user_id=1, query="新能源基金是什么？")
check("agent_loop answer present", len(result["answer"]) > 20, f"len={len(result['answer'])}")
tc_names = [tc["name"] for tc in result["tool_calls"]]
check("agent_loop used tools", "get_fund_info" in tc_names, f"tools={tc_names}")
check("agent_loop usage present", result["usage"].get("total_tokens", 0) > 0)

print(f"  -> tools: {tc_names}")
print(f"  -> A: {result['answer'][:120]}...")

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
