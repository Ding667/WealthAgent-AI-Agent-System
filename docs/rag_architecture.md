# RAG 架构设计文档

## 概述

WealthAgent 的 RAG（Retrieval-Augmented Generation）系统基于 PostgreSQL + pgvector 构建，实现了完整的文档→向量→检索→增强生成闭环。

## 为什么使用 PostgreSQL + pgvector

| 方案 | 优势 | 劣势 |
|------|------|------|
| **pgvector** (本项目) | 与业务数据同库、统一运维、SQL 查询灵活 | 大规模场景性能不如专用向量库 |
| Pinecone / Weaviate | 专用优化、大规模扩展 | 额外运维成本、数据分离 |
| FAISS | 纯内存极快 | 不支持持久化、无 SQL 过滤 |

选择 pgvector 的原因：
1. 项目规模适中（32 篇文档 + 用户上传）
2. 向量数据与业务表可 JOIN 查询（按用户隔离）
3. Docker 一键部署，无需额外服务
4. 生产可平滑迁移到 pgvector.rs 或 pgvectorscale

## 完整 RAG 流程

```
┌─────────────────────────────────────────────────────┐
│                   Document Loading                   │
│   PDF / Markdown / TXT 文件上传                      │
│   ↓ 文件类型检测 + 内容提取                          │
└────────────────────────┬────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────┐
│                     Chunking                         │
│   递归文本分割器                                      │
│   chunk_size=500, chunk_overlap=50                   │
│   ↓ 保留页面/章节元数据                               │
└────────────────────────┬────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────┐
│                    Embedding                         │
│   模型: BAAI/bge-small-zh-v1.5 (512维)               │
│   框架: sentence-transformers                        │
│   加载: 懒加载 + 线程安全单例                         │
│   ↓ float[] → PostgreSQL double precision[]          │
└────────────────────────┬────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────┐
│                  Vector Storage                      │
│   document_chunks 表                                 │
│   embedding 列: double precision[]                   │
│   IVFFlat 索引 (lists=100)                           │
│   ↓ 按 user_id 隔离                                  │
└────────────────────────┬────────────────────────────┘
                         │
         ┌───────────────┴───────────────┐
         │        User Query              │
         └───────────────┬───────────────┘
                         │
┌────────────────────────▼────────────────────────────┐
│               Similarity Search                      │
│   向量化查询 → 余弦相似度 Top-K                       │
│   SQL: ORDER BY embedding <=> query_vector           │
│   ↓ 筛选相似度 ≥ threshold 的结果                     │
└────────────────────────┬────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────┐
│                  MMR Rerank                          │
│   最大边际相关性算法                                  │
│   λ = 0.7 (相关性 vs 多样性平衡)                     │
│   ↓ 避免重复内容，提升答案多样性                       │
└────────────────────────┬────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────┐
│                Context Builder                       │
│   拼接检索到的 chunk 内容                             │
│   格式: [来源: 文档名] chunk内容                      │
│   ↓ 注入 System Prompt                               │
└────────────────────────┬────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────┐
│                LLM Generation                        │
│   DeepSeek Chat API                                  │
│   System Prompt + RAG Context + User Question        │
│   ↓ 流式生成回答 + 返回 rag_sources                   │
└─────────────────────────────────────────────────────┘
```

## Embedding 模型

```python
_MODEL_NAME = "BAAI/bge-small-zh-v1.5"
_EMBEDDING_DIM = 512
```

选择理由：
- BGE 系列在中文场景表现优异 (C-MTEB 榜单前列)
- small 版本 512 维，平衡效果与性能
- sentence-transformers 框架成熟稳定

## 分块策略

```python
chunk_size = 500        # 每块 500 字符
chunk_overlap = 50      # 块间重叠 50 字符
```

选择理由：
- 500 字符 ≈ 中文段落长度，语义完整
- 50 字符重叠保证上下文连续
- 单篇 3000 字文档 → 约 6-7 个 chunk

## 向量数据库设计

```sql
CREATE TABLE document_chunks (
    id SERIAL PRIMARY KEY,
    document_id INTEGER REFERENCES documents(id),
    chunk_index INTEGER,
    content TEXT,
    embedding double precision[],  -- 512 维向量
    metadata JSONB,                -- 页面/章节信息
    created_at TIMESTAMP DEFAULT NOW()
);

-- pgvector 索引
CREATE INDEX idx_chunks_embedding
ON document_chunks
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);
```

## 检索增强生成 (RAG) 核心

```python
# rag_service.py → build_context()
def build_context(query: str, user_id: int) -> dict:
    # 1. 向量化查询
    query_vec = create_embedding(query)

    # 2. 余弦相似度 Top-K 检索
    results = vector_search(query_vec, top_k=10)

    # 3. MMR 重排 → 选择 Top-5
    selected = mmr_rerank(results, k=5, lambda_param=0.7)

    # 4. 构建上下文文本
    context = "\n\n".join(
        f"[来源: {r['title']}] {r['content']}"
        for r in selected
    )

    return {"context": context, "sources": selected}
```

## RAG 与 Agent 协作

```
User: "什么是指数基金？"
       │
       ▼
Agent: 判断 → knowledge_search
       │
       ▼
RAG:   向量检索 → 找到 fund_basics_05_index_fund.md
       │
       ▼
Agent: 基于检索结果生成回答 + 标注来源
       │
       ▼
Response: SSE 流式输出 + rag_sources 卡片
```

## Fallback 机制

1. **RAG 空结果**：不注入上下文，LLM 使用自身知识回答
2. **Embedding 失败**：返回空数组，不阻断对话流程
3. **相似度过滤**：低于阈值 (0.3) 的结果被过滤，避免无关内容
4. **模型加载失败**：首次启动时 lazy load，失败后不重试（需手动检查）

## 知识库管理

### 内置知识库 (32 篇)

```
knowledge_base/
├── fund_basics/          # 基金基础知识 (7篇)
├── asset_allocation/     # 资产配置策略 (6篇)
├── investment_analysis/  # 投资分析方法 (7篇)
├── wealth_management/    # 财富管理理念 (6篇)
└── financial_safety/     # 金融安全与合规 (6篇)
```

### 用户上传文档

- 支持格式: PDF / Markdown / TXT
- 处理方式: Celery 异步任务
- 处理步骤: 解析 → 分块 → Embedding → 存储
- 状态追踪: `processing_status` (pending/processing/completed/failed)
