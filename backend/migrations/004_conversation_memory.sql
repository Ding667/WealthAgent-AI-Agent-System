-- Phase 10-3: Conversation Memory 对话记忆系统
-- 新增 conversation_sessions 和 conversation_messages 两张表

CREATE TABLE IF NOT EXISTS conversation_sessions (
    id          SERIAL PRIMARY KEY,
    user_id_fk  INTEGER NOT NULL REFERENCES users(id),
    title       VARCHAR(255) DEFAULT '新对话',
    created_at  TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS conversation_messages (
    id             SERIAL PRIMARY KEY,
    session_id_fk  INTEGER NOT NULL REFERENCES conversation_sessions(id) ON DELETE CASCADE,
    role           VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant')),
    content        TEXT NOT NULL,
    created_at     TIMESTAMP DEFAULT NOW()
);

-- 索引：加速按 session 查询历史消息
CREATE INDEX IF NOT EXISTS idx_conv_messages_session
    ON conversation_messages(session_id_fk, created_at);

-- 索引：加速按用户查询会话列表
CREATE INDEX IF NOT EXISTS idx_conv_sessions_user
    ON conversation_sessions(user_id_fk, created_at);
