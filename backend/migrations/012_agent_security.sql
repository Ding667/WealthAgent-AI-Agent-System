-- Phase 10-14: Agent Security —— 安全防护
-- 新增 tool_permissions 表

CREATE TABLE IF NOT EXISTS tool_permissions (
    id              SERIAL PRIMARY KEY,
    user_level      VARCHAR(20) UNIQUE NOT NULL,
    allowed_tools   JSON NOT NULL DEFAULT '[]',
    description     VARCHAR(255),
    created_at      TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE tool_permissions IS '工具权限：按用户等级控制可用的 Agent 工具';
COMMENT ON COLUMN tool_permissions.allowed_tools IS '允许使用的工具列表, 空数组=全部允许';

-- 索引
CREATE INDEX IF NOT EXISTS idx_tool_permissions_level
    ON tool_permissions(user_level);

-- 默认种子数据
INSERT INTO tool_permissions (user_level, allowed_tools, description)
VALUES
    ('basic',   '["get_fund_info","calculate_return","analyze_risk"]',            '基础用户：可查询基金、计算收益、分析风险'),
    ('premium', '["get_fund_info","calculate_return","analyze_risk","query_knowledge"]', '高级用户：额外拥有知识库查询权限'),
    ('admin',   '[]',                                                               '管理员：无限制')
ON CONFLICT (user_level) DO NOTHING;
