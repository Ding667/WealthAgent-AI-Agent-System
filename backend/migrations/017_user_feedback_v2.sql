-- Phase 10-21: User Feedback Learning Loop 用户反馈学习闭环
-- 新增 feedback / source 字段到 user_feedbacks

-- 1. 新增结构化反馈字段
ALTER TABLE user_feedbacks ADD COLUMN IF NOT EXISTS feedback TEXT;
ALTER TABLE user_feedbacks ADD COLUMN IF NOT EXISTS source VARCHAR(20) DEFAULT 'user';

COMMENT ON COLUMN user_feedbacks.feedback IS '结构化反馈 (JSON): {category, issue, expected}';
COMMENT ON COLUMN user_feedbacks.source IS '反馈来源: user / auto / admin';

-- 2. 迁移旧评论到 feedback
UPDATE user_feedbacks SET feedback = comment WHERE feedback IS NULL AND comment IS NOT NULL AND comment != '';

-- 3. 新增 Bad Case 索引
CREATE INDEX IF NOT EXISTS idx_user_feedbacks_rating
    ON user_feedbacks(rating);

CREATE INDEX IF NOT EXISTS idx_user_feedbacks_source
    ON user_feedbacks(source);
