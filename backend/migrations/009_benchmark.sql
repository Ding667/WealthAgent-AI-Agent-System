-- Phase 10-10: Agent Benchmark 系统
-- 新增 benchmark_cases 表和 benchmark_results 表

CREATE TABLE IF NOT EXISTS benchmark_cases (
    id                  SERIAL PRIMARY KEY,
    category            VARCHAR(50) NOT NULL,
    question            TEXT NOT NULL,
    expected_behavior   TEXT,
    expected_tools      JSON,
    difficulty          VARCHAR(20) DEFAULT 'medium',
    created_at          TIMESTAMP DEFAULT NOW()
);

COMMENT ON COLUMN benchmark_cases.category IS '测试类别: chat / fund_query / risk_analysis / return_calc / rag_qa / safety';
COMMENT ON COLUMN benchmark_cases.expected_tools IS '预期调用的工具列表, e.g. ["get_fund_info"]';
COMMENT ON COLUMN benchmark_cases.difficulty IS '难度: easy / medium / hard';

CREATE TABLE IF NOT EXISTS benchmark_results (
    id          SERIAL PRIMARY KEY,
    case_id     INTEGER NOT NULL REFERENCES benchmark_cases(id) ON DELETE CASCADE,
    trace_id    INTEGER REFERENCES agent_traces(id) ON DELETE SET NULL,
    score       FLOAT DEFAULT 0.0,
    passed      BOOLEAN DEFAULT FALSE,
    feedback    TEXT,
    created_at  TIMESTAMP DEFAULT NOW()
);

COMMENT ON COLUMN benchmark_results.score IS '评分 0-10';
COMMENT ON COLUMN benchmark_results.passed IS '是否通过（score >= 6）';

-- 索引
CREATE INDEX IF NOT EXISTS idx_benchmark_cases_category
    ON benchmark_cases(category);

CREATE INDEX IF NOT EXISTS idx_benchmark_results_case_id
    ON benchmark_results(case_id);

CREATE INDEX IF NOT EXISTS idx_benchmark_results_created
    ON benchmark_results(created_at DESC);
