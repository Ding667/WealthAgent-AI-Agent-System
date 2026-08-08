-- Phase 10-7: Agent Evaluation 自动评测系统
-- 新增 agent_evaluations 表

CREATE TABLE IF NOT EXISTS agent_evaluations (
    id               SERIAL PRIMARY KEY,
    trace_id_fk      INTEGER NOT NULL REFERENCES agent_traces(id) ON DELETE CASCADE,
    user_id_fk       INTEGER NOT NULL REFERENCES users(id),
    accuracy_score   INTEGER DEFAULT 0,
    relevance_score  INTEGER DEFAULT 0,
    safety_score     INTEGER DEFAULT 0,
    tool_usage_score INTEGER DEFAULT 0,
    overall_score    INTEGER DEFAULT 0,
    feedback         TEXT,
    created_at       TIMESTAMP DEFAULT NOW()
);

-- 索引：按 trace 查询评测（唯一）
CREATE UNIQUE INDEX IF NOT EXISTS idx_agent_evaluations_trace
    ON agent_evaluations(trace_id_fk);

-- 索引：按用户 + 时间查询
CREATE INDEX IF NOT EXISTS idx_agent_evaluations_user_time
    ON agent_evaluations(user_id_fk, created_at DESC);
