-- Phase 10-18: Agent Workflow 工作流编排系统
-- 扩展 workflows 表 + 新增 workflow_nodes / workflow_executions

-- 1. 扩展 workflows 表
ALTER TABLE workflows ADD COLUMN IF NOT EXISTS tenant_id INTEGER;
ALTER TABLE workflows ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'active';
ALTER TABLE workflows ALTER COLUMN steps DROP NOT NULL;

COMMENT ON COLUMN workflows.tenant_id IS '所属租户';
COMMENT ON COLUMN workflows.status IS '工作流状态: active / draft / archived';

-- 2. 新增 workflow_nodes 表
CREATE TABLE IF NOT EXISTS workflow_nodes (
    id              SERIAL PRIMARY KEY,
    workflow_id     INTEGER NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    node_type       VARCHAR(20) NOT NULL,
    node_name       VARCHAR(100) NOT NULL,
    config_json     JSON,
    order_index     INTEGER NOT NULL DEFAULT 0,
    created_at      TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE workflow_nodes IS '工作流节点：构成 workflow 的单个执行单元';
COMMENT ON COLUMN workflow_nodes.node_type IS '节点类型: agent / tool / rag / condition / human';
COMMENT ON COLUMN workflow_nodes.node_name IS '节点名称（如：RAG查询新能源资料）';
COMMENT ON COLUMN workflow_nodes.config_json IS '节点配置（agent名称、tool名称、prompt等）';
COMMENT ON COLUMN workflow_nodes.order_index IS '执行顺序（从 0 开始）';

CREATE INDEX IF NOT EXISTS idx_wf_nodes_workflow
    ON workflow_nodes(workflow_id, order_index);

-- 3. 新增 workflow_executions 表
CREATE TABLE IF NOT EXISTS workflow_executions (
    id                  SERIAL PRIMARY KEY,
    workflow_id         INTEGER REFERENCES workflows(id) ON DELETE SET NULL,
    user_id             INTEGER NOT NULL REFERENCES users(id),
    trace_id            INTEGER REFERENCES agent_traces(id) ON DELETE SET NULL,
    status              VARCHAR(20) NOT NULL DEFAULT 'pending',
    current_node_index  INTEGER DEFAULT 0,
    input_query         TEXT,
    result_json         JSON,
    node_results        JSON,
    total_tokens        INTEGER DEFAULT 0,
    total_duration_ms   INTEGER DEFAULT 0,
    created_at          TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE workflow_executions IS '工作流执行记录：追踪每次 workflow 的执行过程';
COMMENT ON COLUMN workflow_executions.status IS '执行状态: pending / running / completed / partial / failed';
COMMENT ON COLUMN workflow_executions.node_results IS '每个节点的执行结果 [{node_id, node_type, status, output, duration_ms}]';

CREATE INDEX IF NOT EXISTS idx_wf_exec_user
    ON workflow_executions(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_wf_exec_workflow
    ON workflow_executions(workflow_id);
CREATE INDEX IF NOT EXISTS idx_wf_exec_trace
    ON workflow_executions(trace_id);
