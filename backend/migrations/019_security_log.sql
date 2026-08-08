-- Phase 10-23: Enterprise AI Security 企业级AI安全
-- 新增 SecurityLog 安全审计日志表

CREATE TABLE IF NOT EXISTS security_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    risk_type VARCHAR(30) NOT NULL,
    risk_level VARCHAR(10) DEFAULT 'low',
    content TEXT,
    detail TEXT,
    action VARCHAR(10) NOT NULL DEFAULT 'MONITOR',
    created_at TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE security_logs IS '安全审计日志';
COMMENT ON COLUMN security_logs.risk_type IS '风险类型: injection/jailbreak/privilege/violation/false_return/leak';
COMMENT ON COLUMN security_logs.risk_level IS '风险等级: low/medium/high/critical';
COMMENT ON COLUMN security_logs.content IS '触发风险的内容（截断）';
COMMENT ON COLUMN security_logs.detail IS '检测详情 (JSON)';
COMMENT ON COLUMN security_logs.action IS '处理动作: BLOCK/MONITOR/REDACT/PASS';

CREATE INDEX IF NOT EXISTS idx_security_logs_user_id ON security_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_security_logs_risk_type ON security_logs(risk_type);
CREATE INDEX IF NOT EXISTS idx_security_logs_action ON security_logs(action);
CREATE INDEX IF NOT EXISTS idx_security_logs_created_at ON security_logs(created_at);
