-- 027: 创建自定义工具配置表
-- 支持通过管理后台动态添加工具

CREATE TABLE IF NOT EXISTS custom_tool_configs (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    display_name VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    parameters JSONB DEFAULT '[]'::jsonb,
    webhook_url VARCHAR(500),
    tags JSONB DEFAULT '[]'::jsonb,
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE custom_tool_configs IS '自定义工具配置';
COMMENT ON COLUMN custom_tool_configs.name IS '工具名称（全局唯一，英文标识）';
COMMENT ON COLUMN custom_tool_configs.display_name IS '工具显示名称（中文）';
COMMENT ON COLUMN custom_tool_configs.description IS '工具描述（给 AI 看的）';
COMMENT ON COLUMN custom_tool_configs.parameters IS '参数定义: [{name, type, description, required}]';
COMMENT ON COLUMN custom_tool_configs.webhook_url IS '工具执行回调 URL';
COMMENT ON COLUMN custom_tool_configs.tags IS '分类标签列表';
COMMENT ON COLUMN custom_tool_configs.status IS '状态: active / disabled / deleted';
