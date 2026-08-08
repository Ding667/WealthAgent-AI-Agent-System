-- ============================================================
-- Migration: 022_pgvector_index.sql
-- Phase 10-30 (P0-2): 为 document_chunks.embedding 添加 IVFFlat 索引
-- 前提: CREATE EXTENSION IF NOT EXISTS vector; 已执行
-- ============================================================

-- 1. 确保 vector 扩展已安装（幂等）
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. 创建 IVFFlat 索引（余弦距离）
-- lists=100 适合 <10000 chunks，更大数据集建议 sqrt(N)
-- 注意: IVFFlat 索引需要先有数据再创建，且需要 ANALYZE
CREATE INDEX IF NOT EXISTS idx_chunks_embedding_ivfflat
    ON document_chunks
    USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

-- 3. 更新统计信息
ANALYZE document_chunks;

-- 4. 复合索引: 加速按用户过滤的查询
CREATE INDEX IF NOT EXISTS idx_documents_user_status
    ON documents (user_id_fk, status);

-- 5. 外键索引: 加速 JOIN
CREATE INDEX IF NOT EXISTS idx_chunks_document_fk
    ON document_chunks (document_id_fk);

-- 6. 组合索引: 覆盖告警/监控的常见查询
CREATE INDEX IF NOT EXISTS idx_trace_steps_type_created
    ON agent_trace_steps (step_type, created_at DESC);
