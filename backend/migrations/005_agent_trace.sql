-- Phase 10-6: Agent Observability 运行轨迹记录系统
-- 新增 agent_traces 和 agent_trace_steps 两张表

CREATE TABLE IF NOT EXISTS agent_traces (
    id             SERIAL PRIMARY KEY,
    user_id_fk     INTEGER NOT NULL REFERENCES users(id),
    session_id_fk  INTEGER REFERENCES conversation_sessions(id) ON DELETE SET NULL,
    request_id     VARCHAR(36) NOT NULL,
    query          TEXT NOT NULL,
    mode           VARCHAR(20) NOT NULL,
    status         VARCHAR(20) DEFAULT 'running',
    total_tokens   INTEGER DEFAULT 0,
    created_at     TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS agent_trace_steps (
    id             SERIAL PRIMARY KEY,
    trace_id_fk    INTEGER NOT NULL REFERENCES agent_traces(id) ON DELETE CASCADE,
    step_type      VARCHAR(20) NOT NULL,
    step_name      VARCHAR(100),
    input_data     TEXT,
    output_data    TEXT,
    duration_ms    INTEGER,
    created_at     TIMESTAMP DEFAULT NOW()
);

-- 索引：按用户 + 时间查询最近的 trace
CREATE INDEX IF NOT EXISTS idx_agent_traces_user_time
    ON agent_traces(user_id_fk, created_at DESC);

-- 索引：按 trace 查询步骤
CREATE INDEX IF NOT EXISTS idx_agent_trace_steps_trace
    ON agent_trace_steps(trace_id_fk, created_at);
