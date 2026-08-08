-- 020_knowledge_document.sql: Phase 10-24 企业级 RAG 知识管理层
-- 新增 knowledge_documents 表，关联底层 documents 供向量检索

CREATE TABLE IF NOT EXISTS knowledge_documents (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(255) NOT NULL,
    file_path       VARCHAR(500),
    file_type       VARCHAR(50) DEFAULT 'txt',
    status          VARCHAR(20) DEFAULT 'active',
    chunk_count     INTEGER DEFAULT 0,
    document_id     INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    created_at      TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE  knowledge_documents IS 'RAG 知识管理层：PDF/TXT/MD 文档上传与管理';
COMMENT ON COLUMN knowledge_documents.name        IS '文档名称';
COMMENT ON COLUMN knowledge_documents.file_path   IS '文件原始路径';
COMMENT ON COLUMN knowledge_documents.file_type   IS '文件类型: pdf / txt / md';
COMMENT ON COLUMN knowledge_documents.status      IS '状态: active / deleted';
COMMENT ON COLUMN knowledge_documents.chunk_count IS '分块数量';
COMMENT ON COLUMN knowledge_documents.document_id IS '关联底层 Document 记录（供向量检索）';
COMMENT ON COLUMN knowledge_documents.user_id     IS '所属用户';

CREATE INDEX IF NOT EXISTS idx_knowledge_documents_user_id
    ON knowledge_documents(user_id);

CREATE INDEX IF NOT EXISTS idx_knowledge_documents_status
    ON knowledge_documents(status);
