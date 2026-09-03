-- 023: 为 document_chunks 添加 metadata 字段
-- 支持知识库分类、来源、重要性等元数据，提升检索精准度

-- 确保 pg_trgm 扩展已安装（gin_trgm_ops 依赖它，幂等）
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- 添加 metadata JSON 列（可空，向后兼容）
ALTER TABLE document_chunks
ADD COLUMN IF NOT EXISTS metadata JSONB DEFAULT '{}'::jsonb;

-- 索引：加速按 category 过滤的查询
CREATE INDEX IF NOT EXISTS idx_chunks_metadata_category
ON document_chunks USING gin ((metadata->>'category') gin_trgm_ops);

-- 备注
COMMENT ON COLUMN document_chunks.metadata IS 'JSON metadata: {category, source, importance, created_time}';