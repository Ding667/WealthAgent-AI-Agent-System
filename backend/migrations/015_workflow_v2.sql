-- Phase 10-18 v2: Workflow Engine 企业级升级
-- 新增 user_id / config / order / started_at / finished_at
-- 节点类型改为: planner / tool / rag / llm / reflection

-- 1. workflows 表：新增 user_id
ALTER TABLE workflows ADD COLUMN IF NOT EXISTS user_id INTEGER;
COMMENT ON COLUMN workflows.user_id IS '创建者（用户隔离）';

-- 2. workflow_nodes 表：新增 config / order 字段
ALTER TABLE workflow_nodes ADD COLUMN IF NOT EXISTS config JSON;
ALTER TABLE workflow_nodes ADD COLUMN IF NOT EXISTS "order" INTEGER NOT NULL DEFAULT 0;

COMMENT ON COLUMN workflow_nodes.config IS '节点配置（prompt、tool_name、max_retries 等）';
COMMENT ON COLUMN workflow_nodes."order" IS '执行顺序（从 0 开始）';

-- 同步旧数据: config_json → config, order_index → order
UPDATE workflow_nodes SET config = config_json WHERE config IS NULL AND config_json IS NOT NULL;
UPDATE workflow_nodes SET "order" = order_index WHERE "order" = 0 AND order_index > 0;

CREATE INDEX IF NOT EXISTS idx_wf_nodes_order
    ON workflow_nodes(workflow_id, "order");

-- 3. workflow_executions 表：新增 started_at / finished_at
ALTER TABLE workflow_executions ADD COLUMN IF NOT EXISTS started_at TIMESTAMP;
ALTER TABLE workflow_executions ADD COLUMN IF NOT EXISTS finished_at TIMESTAMP;

COMMENT ON COLUMN workflow_executions.started_at IS '执行开始时间';
COMMENT ON COLUMN workflow_executions.finished_at IS '执行结束时间';

-- 4. 同步旧数据：created_at → started_at
UPDATE workflow_executions SET started_at = created_at WHERE started_at IS NULL;
