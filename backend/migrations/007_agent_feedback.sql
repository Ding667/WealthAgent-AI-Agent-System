-- Phase 10-8: Agent Feedback Learning 反馈学习系统
-- 新增 agent_feedback_reports 表

CREATE TABLE IF NOT EXISTS agent_feedback_reports (
    id                      SERIAL PRIMARY KEY,
    user_id_fk              INTEGER REFERENCES users(id),
    period_start            TIMESTAMP NOT NULL,
    period_end              TIMESTAMP NOT NULL,
    total_requests          INTEGER DEFAULT 0,
    average_score           FLOAT DEFAULT 0.0,
    average_safety_score    FLOAT DEFAULT 0.0,
    average_accuracy_score  FLOAT DEFAULT 0.0,
    common_issues           TEXT,
    optimization_suggestions TEXT,
    created_at              TIMESTAMP DEFAULT NOW()
);

-- 索引：按用户 + 时间查询最新报告
CREATE INDEX IF NOT EXISTS idx_feedback_reports_user_time
    ON agent_feedback_reports(user_id_fk, created_at DESC);
