-- 026: 为 knowledge_documents 添加 metadata_json 字段
-- 支持异步处理管线中传递文档元数据到每个 chunk

ALTER TABLE knowledge_documents
    ADD COLUMN IF NOT EXISTS metadata_json JSONB;

COMMENT ON COLUMN knowledge_documents.metadata_json IS '文档元数据（category/source/title 等），异步处理时写入每个 chunk';

-- 索引：按 category 过滤知识库文档
CREATE INDEX IF NOT EXISTS idx_knowledge_documents_metadata_category
    ON knowledge_documents USING gin ((metadata_json->>'category') gin_trgm_ops);
