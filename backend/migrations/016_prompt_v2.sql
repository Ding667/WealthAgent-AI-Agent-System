-- Phase 10-20 v2: PromptTemplate 企业级升级
-- 新增 template / variables / status 字段
-- 旧字段 system_prompt / enabled 保留兼容

-- 1. 新增 template 和 variables 字段
ALTER TABLE prompt_templates ADD COLUMN IF NOT EXISTS template TEXT;
ALTER TABLE prompt_templates ADD COLUMN IF NOT EXISTS variables JSON;
ALTER TABLE prompt_templates ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'active';

COMMENT ON COLUMN prompt_templates.template IS '模板文本（含 {{variable}} 占位符）';
COMMENT ON COLUMN prompt_templates.variables IS '模板变量列表 ["var1", "var2", ...]';
COMMENT ON COLUMN prompt_templates.status IS '生命周期: draft / active / archived';

-- 2. 增大 name 字段长度
ALTER TABLE prompt_templates ALTER COLUMN name TYPE VARCHAR(100);

-- 3. 同步旧数据: system_prompt → template, enabled → status
UPDATE prompt_templates SET template = system_prompt WHERE template IS NULL AND system_prompt IS NOT NULL;
UPDATE prompt_templates SET status = 'active' WHERE status = 'active' AND enabled = true;
UPDATE prompt_templates SET status = 'archived' WHERE status = 'active' AND enabled = false;

-- 4. 新增索引
CREATE INDEX IF NOT EXISTS idx_prompt_name_status
    ON prompt_templates(name, status);

CREATE INDEX IF NOT EXISTS idx_prompt_name_version
    ON prompt_templates(name, version DESC);
