-- Phase 10-13: Human Feedback —— 用户评价系统
-- 新增 user_feedbacks 表

CREATE TABLE IF NOT EXISTS user_feedbacks (
    id          SERIAL PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    trace_id    INTEGER NOT NULL REFERENCES agent_traces(id) ON DELETE CASCADE,
    rating      INTEGER NOT NULL CHECK (rating >= 1 AND rating <= 5),
    comment     TEXT,
    created_at  TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE user_feedbacks IS '用户对 Agent 回答的 1-5 星评价';
COMMENT ON COLUMN user_feedbacks.rating IS '评分 1-5 星';

-- 索引：按用户 + 时间查统计
CREATE INDEX IF NOT EXISTS idx_user_feedbacks_user_created
    ON user_feedbacks(user_id, created_at DESC);

-- 索引：按 trace 查询评价
CREATE INDEX IF NOT EXISTS idx_user_feedbacks_trace
    ON user_feedbacks(trace_id);
