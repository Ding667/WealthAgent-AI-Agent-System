-- Phase 10-17: Agent Async Task 异步任务系统
-- 新增 async_tasks 表

CREATE TABLE IF NOT EXISTS async_tasks (
    id              SERIAL PRIMARY KEY,
    user_id         INTEGER NOT NULL REFERENCES users(id),
    task_type       VARCHAR(30) NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    input_data      JSON,
    output_data     JSON,
    error           TEXT,
    progress        INTEGER DEFAULT 0,
    celery_task_id  VARCHAR(64),
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW(),
    completed_at    TIMESTAMP
);

COMMENT ON TABLE async_tasks IS 'Agent 异步任务：离线 chat / evaluate / benchmark';
COMMENT ON COLUMN async_tasks.status IS 'pending → running → success / failed';
COMMENT ON COLUMN async_tasks.task_type IS 'chat / evaluate / benchmark';
COMMENT ON COLUMN async_tasks.progress IS '进度 0-100';

-- 索引：按用户查任务列表
CREATE INDEX IF NOT EXISTS idx_async_tasks_user_status
    ON async_tasks(user_id, status);

-- 索引：按状态查待执行任务
CREATE INDEX IF NOT EXISTS idx_async_tasks_status
    ON async_tasks(status);
