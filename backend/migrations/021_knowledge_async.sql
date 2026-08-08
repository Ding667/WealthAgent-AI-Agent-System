-- 021_knowledge_async.sql: Phase 10-27 知识库异步处理管线
-- ALTER knowledge_documents 增加异步处理字段

ALTER TABLE knowledge_documents
    ADD COLUMN IF NOT EXISTS processing_status VARCHAR(20) DEFAULT 'completed',
    ADD COLUMN IF NOT EXISTS file_content      BYTEA,
    ADD COLUMN IF NOT EXISTS file_size         INTEGER DEFAULT 0,
    ADD COLUMN IF NOT EXISTS error_message     TEXT,
    ADD COLUMN IF NOT EXISTS task_id           INTEGER REFERENCES async_tasks(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS updated_at        TIMESTAMP DEFAULT NOW();

COMMENT ON COLUMN knowledge_documents.processing_status IS '处理状态: pending / processing / completed / failed';
COMMENT ON COLUMN knowledge_documents.file_content      IS '原始文件字节（处理完成后清空以释放空间）';
COMMENT ON COLUMN knowledge_documents.file_size         IS '文件大小（字节）';
COMMENT ON COLUMN knowledge_documents.error_message     IS '处理失败原因';
COMMENT ON COLUMN knowledge_documents.task_id           IS '关联 Celery 异步任务';
COMMENT ON COLUMN knowledge_documents.updated_at        IS '最后更新时间';

-- 索引：按处理状态查询待处理/失败任务
CREATE INDEX IF NOT EXISTS idx_knowledge_documents_processing_status
    ON knowledge_documents(processing_status);

-- 索引：按 task_id 反向查询
CREATE INDEX IF NOT EXISTS idx_knowledge_documents_task_id
    ON knowledge_documents(task_id);
