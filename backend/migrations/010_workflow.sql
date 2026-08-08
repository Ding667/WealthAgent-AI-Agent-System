-- Phase 10-12: Agent Workflow Engine
-- 新增 workflows 表

CREATE TABLE IF NOT EXISTS workflows (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(100) UNIQUE NOT NULL,
    description     VARCHAR(255),
    steps           JSON NOT NULL,
    enabled         BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE workflows IS 'Agent 工作流：多 Agent 协作的执行步骤序列';
COMMENT ON COLUMN workflows.steps IS '步骤列表 [{"agent":"","task":"","required":true}]';

-- 索引
CREATE INDEX IF NOT EXISTS idx_workflows_enabled
    ON workflows(enabled);
