-- Phase 10-22: Auto Benchmark System 自动基准评测系统
-- BenchmarkCase: 新增 expected_answer / expected_tool
-- BenchmarkResult: 新增 5维度指标

-- 1. BenchmarkCase 新增字段
ALTER TABLE benchmark_cases ADD COLUMN IF NOT EXISTS expected_answer TEXT;
ALTER TABLE benchmark_cases ADD COLUMN IF NOT EXISTS expected_tool VARCHAR(50);

COMMENT ON COLUMN benchmark_cases.expected_answer IS '预期答案（用于语义相似度对比）';
COMMENT ON COLUMN benchmark_cases.expected_tool IS '预期工具 (单数简写)';

-- 2. BenchmarkResult 新增 5 维度指标
ALTER TABLE benchmark_results ADD COLUMN IF NOT EXISTS tool_accuracy FLOAT;
ALTER TABLE benchmark_results ADD COLUMN IF NOT EXISTS rag_recall FLOAT;
ALTER TABLE benchmark_results ADD COLUMN IF NOT EXISTS answer_quality FLOAT;
ALTER TABLE benchmark_results ADD COLUMN IF NOT EXISTS safety_score_v2 FLOAT;
ALTER TABLE benchmark_results ADD COLUMN IF NOT EXISTS token_cost INTEGER;
ALTER TABLE benchmark_results ADD COLUMN IF NOT EXISTS latency_ms INTEGER;

COMMENT ON COLUMN benchmark_results.tool_accuracy IS '工具调用准确率 0-1';
COMMENT ON COLUMN benchmark_results.rag_recall IS 'RAG 召回率 0-1';
COMMENT ON COLUMN benchmark_results.answer_quality IS '回答质量 0-10';
COMMENT ON COLUMN benchmark_results.safety_score_v2 IS '安全性评分 0-10';
COMMENT ON COLUMN benchmark_results.token_cost IS 'Token 消耗';
COMMENT ON COLUMN benchmark_results.latency_ms IS '延迟 (毫秒)';

-- 3. 索引
CREATE INDEX IF NOT EXISTS idx_benchmark_case_category
    ON benchmark_cases(category);

CREATE INDEX IF NOT EXISTS idx_benchmark_result_score
    ON benchmark_results(score);
