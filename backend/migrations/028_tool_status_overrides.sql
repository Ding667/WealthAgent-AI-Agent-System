-- 028: 管理后台 Tool 生命周期覆盖状态
-- 内置 Tool 保留在代码注册表中，通过逻辑删除记录从管理列表和运行时中移除。

CREATE TABLE IF NOT EXISTS tool_status_overrides (
    id SERIAL PRIMARY KEY,
    tool_name VARCHAR(100) UNIQUE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    deleted_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tool_status_overrides_status
    ON tool_status_overrides(status);

COMMENT ON TABLE tool_status_overrides IS '内置和自定义 Tool 的全局生命周期状态覆盖';
COMMENT ON COLUMN tool_status_overrides.status IS '状态: active / disabled / deleted';
