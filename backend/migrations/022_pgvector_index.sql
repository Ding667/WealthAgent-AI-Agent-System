-- ============================================================
-- Migration: 022_pgvector_index.sql
-- Phase 10-30 (P0-2): 普通索引 + 统计信息
--
-- 修复说明（2026-08-17）：
--   原脚本对 document_chunks.embedding 建 IVFFlat 向量索引，但该列在
--   models.py 中定义为 ARRAY(Float)（double precision[]），并非 pgvector
--   的 vector 类型，导致 `USING ivfflat (embedding vector_cosine_ops)`
--   在 postgres 首次初始化时报错、阻断整个初始化流程。
--   当前向量检索走 Python 内存扫描（vector_service._USE_PGVECTOR=False），
--   故移除 IVFFlat 索引，仅保留普通 B-tree 索引与 ANALYZE。
--   未来启用 pgvector 时，需先将 embedding 列迁移为 vector 类型再加回索引。
-- ============================================================

-- 1. 更新统计信息
ANALYZE document_chunks;

-- 2. 复合索引: 加速按用户过滤的查询
CREATE INDEX IF NOT EXISTS idx_documents_user_status
    ON documents (user_id_fk, status);

-- 3. 外键索引: 加速 JOIN
CREATE INDEX IF NOT EXISTS idx_chunks_document_fk
    ON document_chunks (document_id_fk);

-- 4. 组合索引: 覆盖告警/监控的常见查询
CREATE INDEX IF NOT EXISTS idx_trace_steps_type_created
    ON agent_trace_steps (step_type, created_at DESC);
