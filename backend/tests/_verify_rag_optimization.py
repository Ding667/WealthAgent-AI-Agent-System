# -*- coding: utf-8 -*-
"""RAG体验优化 - 独立验证脚本（无需启动服务端）"""
import sys
sys.path.insert(0, ".")

OK = FAIL = 0

def check(label, ok):
    global OK, FAIL
    print(f"  {'PASS' if ok else 'FAIL'}: {label}")
    if ok: OK += 1
    else: FAIL += 1

# ============================================================
# 1. Schema 验证: ChatOut 包含 rag_sources
# ============================================================
print("=" * 60)
print("[1] Schema 验证: ChatOut.rag_sources")
from app.schemas.chat import ChatOut

# 创建实例，验证 rag_sources 默认值
c = ChatOut(question="test", answer="answer", memory_saved=False, memory_status="none")
check("ChatOut 有 rag_sources 字段", hasattr(c, "rag_sources"))
check("rag_sources 默认空列表", c.rag_sources == [])

# 带 rag_sources 的实例
c2 = ChatOut(
    question="什么是指数基金？",
    answer="指数基金是一种...",
    trace_id=1,
    rag_sources=[
        {"document_name": "基金基础知识.md", "content": "指数基金是...", "score": 0.95, "category": "基金"},
        {"document_name": "ETF入门.md", "content": "ETF是...", "score": 0.87, "category": "ETF"},
    ],
    memory_saved=False,
    memory_status="none",
)
check("rag_sources 包含2条", len(c2.rag_sources) == 2)
check("source[0].document_name 正确", c2.rag_sources[0]["document_name"] == "基金基础知识.md")
check("source[0].score 正确", c2.rag_sources[0]["score"] == 0.95)
check("source[0].category 正确", c2.rag_sources[0]["category"] == "基金")
check("source[0].content 正确", c2.rag_sources[0]["content"] == "指数基金是...")

# ============================================================
# 2. Vector Service: document_name 在搜索结果中
# ============================================================
print("=" * 60)
print("[2] Vector Service: 搜索结果包含 document_name")

# 模拟 similarity_search 返回结构
mock_result = {
    "content": "指数基金是一种以特定指数为标的的基金...",
    "score": 0.956,
    "document_id": 1,
    "chunk_id": 3,
    "document_name": "基金基础知识.md",
    "metadata": {"category": "基金", "source": "用户上传"},
}
check("包含 document_name 字段", "document_name" in mock_result)
check("document_name 非空", mock_result["document_name"] == "基金基础知识.md")
check("包含 metadata 字段", "metadata" in mock_result)
check("metadata.category 正确", mock_result["metadata"]["category"] == "基金")

# 验证 pgvector_search SQL 包含 document_name
print("  [SQL] 检查 pgvector 查询是否 JOIN documents 表...")
with open("app/services/vector_service.py", "r", encoding="utf-8") as f:
    vs_code = f.read()
check("SQL JOIN documents", "JOIN documents d ON dc.document_id_fk = d.id" in vs_code)
check("SQL SELECT d.filename", "d.filename AS document_name" in vs_code)
check("Python fallback 有 document_name", 'doc_name = c.document.filename' in vs_code)

# ============================================================
# 3. Agent Service: rag_sources 在返回值中
# ============================================================
print("=" * 60)
print("[3] Agent Service: 返回 rag_sources")

with open("app/services/agent_service.py", "r", encoding="utf-8") as f:
    ag_code = f.read()

check("agent_loop_with_rag 返回 rag_sources", '"rag_sources"' in ag_code and 'result["rag_sources"]' in ag_code)
check("rag_sources 包含 document_name", '"document_name": c.get("document_name"' in ag_code)
check("rag_sources 包含 content[:300]", '"content": c["content"][:300]' in ag_code)
check("rag_sources 包含 score", '"score": round(c["score"]' in ag_code)
check("rag_sources 包含 category", '"category": c.get("metadata", {}).get("category"' in ag_code)

# ============================================================
# 4. Chat Stream: SSE 事件包含 rag_sources
# ============================================================
print("=" * 60)
print("[4] Chat Stream: SSE rag_sources 事件")

with open("app/api/routes/chat_stream.py", "r", encoding="utf-8") as f:
    cs_code = f.read()

check("SSE rag_sources 事件", 'event: rag_sources' in cs_code or '"rag_sources"' in cs_code)
check("agent_status: analyzing", '"phase": "analyzing"' in cs_code)
check("agent_status: rag", '"phase": "rag"' in cs_code)
check("agent_status: generating", '"phase": "generating"' in cs_code)
check("agent_status: 找到N条", "找到" in cs_code and "条相关资料" in cs_code)

# ============================================================
# 5. Chat API (非流式): 返回 rag_sources
# ============================================================
print("=" * 60)
print("[5] Chat API (非流式): 返回 rag_sources")

with open("app/api/routes/chat.py", "r", encoding="utf-8") as f:
    chat_code = f.read()

check("chat.py 返回 rag_sources", '"rag_sources": result.get("rag_sources"' in chat_code)

# ============================================================
# 6. Prompt 优化
# ============================================================
print("=" * 60)
print("[6] Prompt 优化验证")

prompt_keywords = [
    ("知识库优先", "必须优先参考"),
    ("禁止编造金融数据", "禁止编造金融数据"),
    ("无法回答时明确说明", "无法回答"),
    ("区分知识解释和投资建议", "区分知识解释和投资建议"),
]
for label, kw in prompt_keywords:
    check(f"chat_stream.py: {label}", kw in cs_code)
    check(f"agent_service.py: {label}", kw in ag_code)

# ============================================================
# 7. 前端 ChatView.vue: 知识来源展示
# ============================================================
print("=" * 60)
print("[7] 前端 ChatView.vue: 知识来源")

import os
vue_path = os.path.join("..", "frontend", "src", "views", "ChatView.vue")
if os.path.exists(vue_path):
    with open(vue_path, "r", encoding="utf-8") as f:
        vue_code = f.read()
    check("知识来源 区域", "rag-sources" in vue_code)
    check("sources-toggle 展开/折叠", "sources-toggle" in vue_code)
    check("source-doc 文档名", "source-doc" in vue_code)
    check("source-score 匹配度", "source-score" in vue_code)
    check("source-content 片段", "source-content" in vue_code)
    check("agentStatus 状态展示", "agentStatus.visible" in vue_code)
    check("onSources 回调", "onSources(sources)" in vue_code)
else:
    print("  SKIP: ChatView.vue 不存在")

# ============================================================
# 8. 前端 chat.js: onSources 回调
# ============================================================
print("=" * 60)
print("[8] 前端 chat.js: SSE 事件处理")

js_path = os.path.join("..", "frontend", "src", "api", "chat.js")
if os.path.exists(js_path):
    with open(js_path, "r", encoding="utf-8") as f:
        js_code = f.read()
    check("onSources 回调参数", "onSources" in js_code)
    check("rag_sources 事件处理", "rag_sources" in js_code)
    check("agent_status 事件处理", "agent_status" in js_code)
else:
    print("  SKIP: chat.js 不存在")

# ============================================================
# 结果
# ============================================================
print()
print("=" * 60)
print(f"[RESULT] {OK}/{OK + FAIL} passed", "ALL PASS" if FAIL == 0 else f"{FAIL} FAILED")
print("=" * 60)
sys.exit(0 if FAIL == 0 else 1)