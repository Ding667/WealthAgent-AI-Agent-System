-- Phase 10-9: Prompt Management —— Prompt 版本管理
-- 新增 prompt_templates 表

CREATE TABLE IF NOT EXISTS prompt_templates (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(50) NOT NULL,
    version         INTEGER NOT NULL DEFAULT 1,
    system_prompt   TEXT NOT NULL,
    description     VARCHAR(255),
    enabled         BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMP DEFAULT NOW()
);

-- 索引：按 name + enabled 快速获取激活 prompt
CREATE INDEX IF NOT EXISTS idx_prompt_templates_name_enabled
    ON prompt_templates(name, enabled);

-- 索引：按 name + version 用于回滚查询
CREATE INDEX IF NOT EXISTS idx_prompt_templates_name_version
    ON prompt_templates(name, version);
