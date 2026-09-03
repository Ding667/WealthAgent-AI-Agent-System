-- 029: 统一系统事件日志
-- 用于管理后台审计、认证、Tool、Agent、RAG、任务和系统异常事件。
-- 详细安全检测仍保留在 security_logs 表中。

CREATE TABLE IF NOT EXISTS system_logs (
    id SERIAL PRIMARY KEY,
    occurred_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    category VARCHAR(30) NOT NULL,
    event_code VARCHAR(100) NOT NULL,
    severity VARCHAR(10) NOT NULL DEFAULT 'info',
    status VARCHAR(20) NOT NULL DEFAULT 'success',
    message VARCHAR(500) NOT NULL,
    detail JSON,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_username_snapshot VARCHAR(100),
    subject_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    tenant_id INTEGER REFERENCES tenants(id) ON DELETE SET NULL,
    resource_type VARCHAR(50),
    resource_id VARCHAR(255),
    request_id VARCHAR(64),
    trace_id VARCHAR(64),
    session_id VARCHAR(64),
    http_method VARCHAR(10),
    http_path VARCHAR(500),
    ip_address VARCHAR(64),
    user_agent VARCHAR(500),
    duration_ms INTEGER,
    error_code VARCHAR(100),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

COMMENT ON TABLE system_logs IS '统一系统事件日志（管理员、认证、Agent、Tool、RAG、任务和系统异常）';
COMMENT ON COLUMN system_logs.category IS '日志分类: access/auth/admin/security/agent/tool/rag/task/system/error';
COMMENT ON COLUMN system_logs.event_code IS '稳定的事件代码，例如 admin.tool.deleted';
COMMENT ON COLUMN system_logs.severity IS '严重级别: info/warning/error/critical';
COMMENT ON COLUMN system_logs.status IS '结果状态: started/success/failed/rejected/timeout/partial';
COMMENT ON COLUMN system_logs.detail IS '脱敏后的结构化 JSON';

CREATE INDEX IF NOT EXISTS idx_system_logs_occurred_at
    ON system_logs(occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_system_logs_category_occurred_at
    ON system_logs(category, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_system_logs_event_code_occurred_at
    ON system_logs(event_code, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_system_logs_severity_status
    ON system_logs(severity, status);
CREATE INDEX IF NOT EXISTS idx_system_logs_actor_user_id
    ON system_logs(actor_user_id);
CREATE INDEX IF NOT EXISTS idx_system_logs_subject_user_id
    ON system_logs(subject_user_id);
CREATE INDEX IF NOT EXISTS idx_system_logs_resource
    ON system_logs(resource_type, resource_id);
CREATE INDEX IF NOT EXISTS idx_system_logs_request_id
    ON system_logs(request_id);
CREATE INDEX IF NOT EXISTS idx_system_logs_trace_id
    ON system_logs(trace_id);
CREATE INDEX IF NOT EXISTS idx_system_logs_tenant_id
    ON system_logs(tenant_id);
