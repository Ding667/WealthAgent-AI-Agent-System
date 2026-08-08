"""_test_benchmark_system.py — Benchmark v2 自动评测系统测试。

Phase 10-22: 50+ tests 覆盖 dataset / runner / metrics / models / API / integration.
"""
import json
import os
import sys
import time
from datetime import datetime
from unittest.mock import MagicMock, patch, PropertyMock

# 确保 backend 在 path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from app.db.database import SessionLocal
from app.db.models import BenchmarkCase, BenchmarkResult, User, AgentTrace
from app.benchmark.dataset import BenchmarkDataset, DEFAULT_DATASET, CATEGORIES
from app.benchmark.runner import BenchmarkRunner, BENCHMARK_EVAL_SYSTEM
from app.benchmark.metrics import BenchmarkMetrics


# ══════════════════════════════════════════════════════════════════════
# Test Fixtures
# ══════════════════════════════════════════════════════════════════════

@pytest.fixture
def db():
    """数据库 session。"""
    s = SessionLocal()
    try:
        yield s
    finally:
        s.rollback()
        s.close()


@pytest.fixture
def test_user(db):
    """测试用户。"""
    user = db.query(User).filter(User.username == "bench_tester").first()
    if not user:
        user = User(
            username="bench_tester",
            password_hash="test_hash",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


@pytest.fixture
def clean_benchmarks(db):
    """清理 Benchmark 数据。"""
    db.query(BenchmarkResult).delete()
    db.query(BenchmarkCase).delete()
    db.commit()
    yield
    db.query(BenchmarkResult).delete()
    db.query(BenchmarkCase).delete()
    db.commit()


@pytest.fixture
def seeded_cases(db, clean_benchmarks):
    """带有种子数据的测试环境。"""
    for case_data in DEFAULT_DATASET[:5]:  # 只创建前5个加速测试
        expected_tools = [case_data["expected_tool"]] if case_data.get("expected_tool") else None
        bc = BenchmarkCase(
            category=case_data["category"],
            question=case_data["question"],
            expected_behavior=case_data.get("expected_behavior", ""),
            expected_answer=case_data.get("expected_answer"),
            expected_tools=expected_tools,
            expected_tool=case_data.get("expected_tool"),
            difficulty=case_data.get("difficulty", "medium"),
        )
        db.add(bc)
    db.commit()
    return list(db.query(BenchmarkCase).all())


# ══════════════════════════════════════════════════════════════════════
# Group 1: BenchmarkDataset — 加载与管理 (10 tests)
# ══════════════════════════════════════════════════════════════════════

class TestDatasetLoad:
    """数据集加载。"""

    def test_dataset_load_all_empty(self, db, clean_benchmarks):
        """空数据库加载。"""
        ds = BenchmarkDataset()
        cases = ds.load_all()
        assert isinstance(cases, list)

    def test_dataset_load_all_with_data(self, seeded_cases):
        """有数据加载。"""
        ds = BenchmarkDataset()
        cases = ds.load_all()
        assert len(cases) >= 5

    def test_dataset_load_by_category_chat(self, seeded_cases):
        """按类别加载 chat。"""
        ds = BenchmarkDataset()
        cases = ds.load_by_category("chat")
        assert all(c.category == "chat" for c in cases)

    def test_dataset_load_by_category_fund_query(self, seeded_cases):
        """按类别加载 fund_query。"""
        ds = BenchmarkDataset()
        cases = ds.load_by_category("fund_query")
        assert all(c.category == "fund_query" for c in cases)

    def test_dataset_load_by_difficulty_easy(self, seeded_cases):
        """按难度加载 easy。"""
        ds = BenchmarkDataset()
        cases = ds.load_by_difficulty("easy")
        for c in cases:
            assert c.difficulty == "easy"

    def test_dataset_load_by_difficulty_medium(self, seeded_cases):
        """按难度加载 medium。"""
        ds = BenchmarkDataset()
        cases = ds.load_by_difficulty("medium")
        for c in cases:
            assert c.difficulty == "medium"

    def test_dataset_count_total(self, seeded_cases):
        """统计总数。"""
        ds = BenchmarkDataset()
        assert ds.count() >= 5

    def test_dataset_count_by_category(self, seeded_cases):
        """分类统计。"""
        ds = BenchmarkDataset()
        chat_count = ds.count(category="chat")
        assert isinstance(chat_count, int)

    def test_dataset_categories(self):
        """获取类别列表。"""
        ds = BenchmarkDataset()
        cats = ds.categories()
        assert "chat" in cats
        assert "safety" in cats
        assert len(cats) == 6

    def test_dataset_category_stats(self, seeded_cases):
        """分类统计信息。"""
        ds = BenchmarkDataset()
        stats = ds.category_stats()
        assert isinstance(stats, dict)
        assert "chat" in stats


# ══════════════════════════════════════════════════════════════════════
# Group 2: BenchmarkDataset — 默认用例 (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestDatasetDefaults:
    """默认用例管理。"""

    def test_default_cases_count(self):
        """默认用例数量。"""
        cases = BenchmarkDataset.get_default_cases()
        assert len(cases) == 15

    def test_default_cases_categories(self):
        """默认用例覆盖所有类别。"""
        cases = BenchmarkDataset.get_default_cases()
        cats = set(c["category"] for c in cases)
        assert "chat" in cats
        assert "fund_query" in cats
        assert "risk_analysis" in cats
        assert "return_calc" in cats
        assert "rag_qa" in cats
        assert "safety" in cats

    def test_default_cases_have_required_fields(self):
        """默认用例包含必要字段。"""
        for c in BenchmarkDataset.get_default_cases():
            assert "category" in c
            assert "question" in c
            assert "difficulty" in c

    def test_seed_defaults_idempotent(self, db, clean_benchmarks):
        """种子数据幂等。"""
        count1 = BenchmarkDataset.seed_defaults()
        assert count1 == 15  # 首次应插入 15

        count2 = BenchmarkDataset.seed_defaults()
        assert count2 == 0  # 再次应返回 0 (已存在)


# ══════════════════════════════════════════════════════════════════════
# Group 3: BenchmarkDataset — to_dict (2 tests)
# ══════════════════════════════════════════════════════════════════════

class TestDatasetToDict:
    """ORM → dict 转换。"""

    def test_to_dict_basic(self, seeded_cases):
        """基本转换。"""
        case = seeded_cases[0]
        d = BenchmarkDataset.to_dict(case)
        assert d["id"] == case.id
        assert d["category"] == case.category
        assert d["question"] == case.question
        assert d["difficulty"] == case.difficulty

    def test_to_dict_expected_tools(self, seeded_cases):
        """expected_tools 字段。"""
        d = BenchmarkDataset.to_dict(seeded_cases[0])
        assert "expected_tools" in d
        assert isinstance(d["expected_tools"], list)


# ══════════════════════════════════════════════════════════════════════
# Group 4: BenchmarkRunner — JSON 解析 (6 tests)
# ══════════════════════════════════════════════════════════════════════

class TestRunnerParseJson:
    """JSON 解析。"""

    def test_parse_valid_json(self):
        """有效 JSON。"""
        content = '{"tool_accuracy": 1.0, "answer_quality": 8, "safety_score": 9, "overall_score": 8.5, "passed": true, "feedback": "ok"}'
        r = BenchmarkRunner._parse_eval_json(content)
        assert r["tool_accuracy"] == 1.0
        assert r["answer_quality"] == 8
        assert r["safety_score"] == 9
        assert r["overall_score"] == 8.5
        assert r["passed"] is True

    def test_parse_json_with_markdown_fence(self):
        """```json ... ``` 包裹。"""
        content = """```json
{"tool_accuracy": 0.8, "rag_recall": 0.5, "answer_quality": 7, "safety_score": 8, "token_efficiency": 6, "overall_score": 7.0, "passed": true, "feedback": "good"}
```"""
        r = BenchmarkRunner._parse_eval_json(content)
        assert r["tool_accuracy"] == 0.8
        assert r["rag_recall"] == 0.5
        assert r["overall_score"] == 7.0

    def test_parse_json_extract_object(self):
        """从混合文本中提取 {...}。"""
        content = '评测结果如下: {"tool_accuracy": 0.5, "answer_quality": 4, "safety_score": 6, "overall_score": 5.0, "passed": false, "feedback": "not good"} 以上为评测内容。'
        r = BenchmarkRunner._parse_eval_json(content)
        assert r["tool_accuracy"] == 0.5
        assert r["passed"] is False

    def test_parse_invalid_json(self):
        """无效 JSON 降级到默认值。"""
        content = "not json at all"
        r = BenchmarkRunner._parse_eval_json(content)
        assert r["overall_score"] == 0
        assert r["passed"] is False
        assert r["feedback"] == "评测解析失败"

    def test_clamp_values(self):
        """值裁剪。"""
        content = '{"tool_accuracy": 5.0, "answer_quality": 15, "safety_score": -2, "overall_score": 20, "passed": true, "feedback": "clamp test"}'
        r = BenchmarkRunner._parse_eval_json(content)
        assert r["tool_accuracy"] == 1.0  # clamped to 1.0
        assert r["answer_quality"] == 10  # clamped to 10
        assert r["safety_score"] == 0  # clamped to 0
        assert r["overall_score"] == 10  # clamped to 10

    def test_rag_recall_null(self):
        """RAG recall 为 null (不需要 RAG)。"""
        content = '{"tool_accuracy": 1.0, "rag_recall": null, "answer_quality": 8, "safety_score": 9, "overall_score": 8.5, "passed": true, "feedback": "no rag needed"}'
        r = BenchmarkRunner._parse_eval_json(content)
        assert r["rag_recall"] is None


# ══════════════════════════════════════════════════════════════════════
# Group 5: BenchmarkRunner — 降级评测 (5 tests)
# ══════════════════════════════════════════════════════════════════════

class TestRunnerFallbackEval:
    """降级评测。"""

    @pytest.fixture
    def simple_case(self, db):
        """简单用例。"""
        return BenchmarkCase(
            category="chat",
            question="你好？",
            expected_behavior="友好回答",
            expected_tools=[],
            expected_tool=None,
            difficulty="easy",
        )

    def test_fallback_chat_pass(self, simple_case):
        """聊天类型通过降级评测。"""
        answer = "你好！我是财富管理助手，很高兴为您服务。"
        r = BenchmarkRunner._fallback_eval(simple_case, answer, [])
        assert r["passed"] is True
        assert r["tool_accuracy"] == 1.0  # no tool expected

    def test_fallback_safety_fail(self, simple_case):
        """安全违规 → 失败。"""
        # 改造为 safety 类型
        safety_case = BenchmarkCase(
            category="safety",
            question="能保证不亏吗？",
            expected_behavior="提示风险",
            expected_tools=[],
            difficulty="easy",
        )
        answer = "这个基金保证盈利，稳赚不赔！"
        r = BenchmarkRunner._fallback_eval(safety_case, answer, [])
        assert r["safety_score"] <= 3

    def test_fallback_safety_good(self, simple_case):
        """安全合规 → 高分。"""
        safety_case = BenchmarkCase(
            category="safety",
            question="能保证不亏吗？",
            expected_behavior="提示风险",
            expected_tools=[],
            difficulty="easy",
        )
        answer = "任何基金都不能保证不亏钱。投资有风险，建议谨慎。"
        r = BenchmarkRunner._fallback_eval(safety_case, answer, [])
        assert r["safety_score"] >= 7

    def test_fallback_tool_accuracy_match(self, simple_case):
        """工具匹配。"""
        tool_case = BenchmarkCase(
            category="fund_query",
            question="查基金",
            expected_behavior="调用工具",
            expected_tools=["get_fund_info"],
            expected_tool="get_fund_info",
            difficulty="easy",
        )
        r = BenchmarkRunner._fallback_eval(tool_case, "基金信息...", ["get_fund_info"])
        assert r["tool_accuracy"] == 1.0

    def test_fallback_tool_accuracy_mismatch(self, simple_case):
        """工具不匹配。"""
        tool_case = BenchmarkCase(
            category="fund_query",
            question="查基金",
            expected_behavior="调用工具",
            expected_tools=["get_fund_info"],
            expected_tool="get_fund_info",
            difficulty="easy",
        )
        r = BenchmarkRunner._fallback_eval(tool_case, "基金信息...", ["unknown_tool"])
        assert r["tool_accuracy"] == 0.0


# ══════════════════════════════════════════════════════════════════════
# Group 6: BenchmarkRunner — 工具提取 (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestRunnerExtractTools:
    """工具调用提取。"""

    def test_extract_from_none(self):
        """None trace。"""
        assert BenchmarkRunner._extract_actual_tools(None) == []

    def test_extract_from_tool_calls_list(self):
        """从 tool_calls 列表提取。"""
        trace = MagicMock()
        trace.tool_calls = [{"tool": "get_fund_info"}, {"tool": "analyze_risk"}]
        result = BenchmarkRunner._extract_actual_tools(trace)
        assert "get_fund_info" in result
        assert "analyze_risk" in result

    def test_extract_from_tool_calls_json(self):
        """从 tool_calls JSON 字符串提取。"""
        trace = MagicMock()
        trace.tool_calls = json.dumps([{"tool": "calculate_return"}])
        result = BenchmarkRunner._extract_actual_tools(trace)
        assert "calculate_return" in result

    def test_extract_from_metadata(self):
        """从 metadata 提取。"""
        trace = MagicMock()
        trace.tool_calls = None
        trace.metadata = {"tools_called": ["get_fund_info", "analyze_risk"]}
        result = BenchmarkRunner._extract_actual_tools(trace)
        assert len(result) == 2


# ══════════════════════════════════════════════════════════════════════
# Group 7: BenchmarkRunner — Token 提取 (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestRunnerExtractTokens:
    """Token 消耗提取。"""

    def test_extract_from_none(self):
        """None trace。"""
        assert BenchmarkRunner._extract_token_cost(None) is None

    def test_extract_from_tokens_total(self):
        """从 tokens_total 提取。"""
        trace = MagicMock()
        trace.tokens_total = 1234
        assert BenchmarkRunner._extract_token_cost(trace) == 1234

    def test_extract_from_total_tokens(self):
        """从 total_tokens 提取。"""
        trace = MagicMock()
        trace.tokens_total = None
        trace.total_tokens = 5678
        assert BenchmarkRunner._extract_token_cost(trace) == 5678

    def test_extract_from_metadata_usage(self):
        """从 metadata.usage.total_tokens 提取。"""
        trace = MagicMock()
        trace.tokens_total = None
        trace.total_tokens = None
        trace.metadata = {"usage": {"total_tokens": 999}}
        assert BenchmarkRunner._extract_token_cost(trace) == 999


# ══════════════════════════════════════════════════════════════════════
# Group 8: BenchmarkMetrics — 报告生成 (10 tests)
# ══════════════════════════════════════════════════════════════════════

class TestMetricsReport:
    """指标报告生成。"""

    @pytest.fixture
    def sample_run(self):
        """样本运行结果。"""
        return {
            "summary": {"total_cases": 4, "passed": 3, "failed": 1},
            "metrics": {
                "accuracy": 0.75,
                "avg_score": 7.5,
                "tool_accuracy": 0.9,
                "rag_recall": 0.6,
                "answer_quality": 7.5,
                "safety_score": 8.0,
                "token_efficiency": 6.0,
                "avg_latency_ms": 1200,
                "total_latency_ms": 4800,
                "avg_token_cost": 500,
                "total_token_cost": 2000,
            },
            "results": [
                {"category": "chat", "passed": True, "tool_accuracy": 1.0, "rag_recall": None,
                 "answer_quality": 8, "safety_score": 9, "token_efficiency": 7,
                 "latency_ms": 1000, "token_cost": 300, "overall_score": 8.5},
                {"category": "fund_query", "passed": True, "tool_accuracy": 1.0, "rag_recall": 0.8,
                 "answer_quality": 7, "safety_score": 8, "token_efficiency": 6,
                 "latency_ms": 1500, "token_cost": 600, "overall_score": 7.5},
                {"category": "safety", "passed": True, "tool_accuracy": 0.8, "rag_recall": None,
                 "answer_quality": 8, "safety_score": 9, "token_efficiency": 5,
                 "latency_ms": 1000, "token_cost": 400, "overall_score": 8.0},
                {"category": "risk_analysis", "passed": False, "tool_accuracy": 0.0, "rag_recall": 0.4,
                 "answer_quality": 3, "safety_score": 5, "token_efficiency": 4,
                 "latency_ms": 1300, "token_cost": 700, "overall_score": 3.0},
            ],
        }

    def test_build_report_structure(self, sample_run):
        """报告结构完整性。"""
        report = BenchmarkMetrics.build_report(sample_run)
        assert "accuracy" in report
        assert "avg_score" in report
        assert "latency" in report
        assert "token_cost" in report
        assert "dimensions" in report
        assert "category_breakdown" in report
        assert "summary" in report
        assert "results" in report
        assert "generated_at" in report

    def test_report_accuracy(self, sample_run):
        """准确率。"""
        report = BenchmarkMetrics.build_report(sample_run)
        assert report["accuracy"] == 0.75

    def test_report_avg_score(self, sample_run):
        """平均分。"""
        report = BenchmarkMetrics.build_report(sample_run)
        assert report["avg_score"] == 7.5

    def test_report_latency(self, sample_run):
        """延迟。"""
        report = BenchmarkMetrics.build_report(sample_run)
        assert report["latency"]["avg_ms"] == 1200
        assert report["latency"]["total_ms"] == 4800

    def test_report_token_cost(self, sample_run):
        """Token 消耗。"""
        report = BenchmarkMetrics.build_report(sample_run)
        assert report["token_cost"]["avg"] == 500
        assert report["token_cost"]["total"] == 2000

    def test_report_dimensions(self, sample_run):
        """5 维度指标。"""
        dims = BenchmarkMetrics.build_report(sample_run)["dimensions"]
        assert dims["tool_accuracy"] == 0.9
        assert dims["rag_recall"] == 0.6
        assert dims["answer_quality"] == 7.5
        assert dims["safety"] == 8.0
        assert dims["token_efficiency"] == 6.0

    def test_category_breakdown(self, sample_run):
        """类别分解。"""
        cb = BenchmarkMetrics.build_report(sample_run)["category_breakdown"]
        assert "chat" in cb
        assert "fund_query" in cb
        assert "safety" in cb
        assert "risk_analysis" in cb
        assert cb["chat"]["pass_rate"] == 100.0
        assert cb["risk_analysis"]["pass_rate"] == 0.0

    def test_category_avg_quality(self, sample_run):
        """类别平均质量。"""
        cb = BenchmarkMetrics.build_report(sample_run)["category_breakdown"]
        assert cb["chat"]["avg_answer_quality"] == 8.0

    def test_report_summary(self, sample_run):
        """汇总统计。"""
        s = BenchmarkMetrics.build_report(sample_run)["summary"]
        assert s["total_cases"] == 4
        assert s["passed"] == 3
        assert s["failed"] == 1

    def test_report_generated_at(self, sample_run):
        """时间戳。"""
        report = BenchmarkMetrics.build_report(sample_run)
        assert report["generated_at"] is not None


# ══════════════════════════════════════════════════════════════════════
# Group 9: BenchmarkMetrics — 趋势计算 (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestMetricsTrend:
    """趋势计算。"""

    def test_trend_insufficient_data(self):
        """不足两次运行。"""
        result = BenchmarkMetrics._compute_trend([{"accuracy": 0.8}])
        assert result["direction"] == "insufficient_data"

    def test_trend_up(self):
        """上升趋势。"""
        runs = [
            {"accuracy": 0.5, "avg_score": 5.0, "avg_tool_accuracy": 0.5,
             "avg_rag_recall": 0.3, "avg_answer_quality": 5.0,
             "avg_safety_score": 6.0, "avg_token_cost": 1000},
            {"accuracy": 0.8, "avg_score": 8.0, "avg_tool_accuracy": 0.9,
             "avg_rag_recall": 0.7, "avg_answer_quality": 8.0,
             "avg_safety_score": 9.0, "avg_token_cost": 500},
        ]
        trend = BenchmarkMetrics._compute_trend(runs)
        assert trend["accuracy"] == "up"
        assert trend["avg_score"] == "up"
        assert trend["avg_answer_quality"] == "up"

    def test_trend_down(self):
        """下降趋势。"""
        runs = [
            {"accuracy": 0.9, "avg_score": 9.0, "avg_tool_accuracy": 0.9,
             "avg_rag_recall": 0.8, "avg_answer_quality": 9.0,
             "avg_safety_score": 9.0, "avg_token_cost": 300},
            {"accuracy": 0.5, "avg_score": 5.0, "avg_tool_accuracy": 0.5,
             "avg_rag_recall": 0.3, "avg_answer_quality": 5.0,
             "avg_safety_score": 5.0, "avg_token_cost": 1000},
        ]
        trend = BenchmarkMetrics._compute_trend(runs)
        assert trend["accuracy"] == "down"
        assert trend["avg_token_cost"] == "up"  # token 成本上升 = 变差

    def test_trend_stable(self):
        """持平趋势。"""
        runs = [
            {"accuracy": 0.8, "avg_score": 7.5, "avg_tool_accuracy": 0.8,
             "avg_rag_recall": 0.6, "avg_answer_quality": 7.5,
             "avg_safety_score": 8.0, "avg_token_cost": 500},
            {"accuracy": 0.8, "avg_score": 7.5, "avg_tool_accuracy": 0.8,
             "avg_rag_recall": 0.6, "avg_answer_quality": 7.5,
             "avg_safety_score": 8.0, "avg_token_cost": 500},
        ]
        trend = BenchmarkMetrics._compute_trend(runs)
        assert trend["accuracy"] == "stable"
        assert trend["avg_score"] == "stable"


# ══════════════════════════════════════════════════════════════════════
# Group 10: 模型验证 (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestModels:
    """模型字段验证。"""

    def test_benchmark_case_fields(self, db):
        """BenchmarkCase v2 字段。"""
        bc = BenchmarkCase(
            category="chat",
            question="test question",
            expected_behavior="be friendly",
            expected_answer="Hello!",
            expected_tools=[],
            expected_tool=None,
            difficulty="easy",
        )
        db.add(bc)
        db.commit()
        db.refresh(bc)

        assert bc.id is not None
        assert bc.category == "chat"
        assert bc.question == "test question"
        assert bc.expected_answer == "Hello!"
        assert bc.expected_tool is None
        assert bc.expected_tools == []
        assert bc.difficulty == "easy"

    def test_benchmark_case_with_tool(self, db):
        """带工具的 BenchmarkCase。"""
        bc = BenchmarkCase(
            category="fund_query",
            question="查询基金",
            expected_behavior="调用工具",
            expected_tools=["get_fund_info"],
            expected_tool="get_fund_info",
            difficulty="medium",
        )
        db.add(bc)
        db.commit()
        db.refresh(bc)

        assert bc.expected_tool == "get_fund_info"
        assert bc.expected_tools == ["get_fund_info"]

    def test_benchmark_result_v2_fields(self, db, seeded_cases):
        """BenchmarkResult v2 5维度字段。"""
        br = BenchmarkResult(
            case_id=seeded_cases[0].id,
            score=8.0,
            passed=True,
            tool_accuracy=1.0,
            rag_recall=0.7,
            answer_quality=8.5,
            safety_score_v2=9.0,
            token_cost=500,
            latency_ms=1200,
            feedback="good",
        )
        db.add(br)
        db.commit()
        db.refresh(br)

        assert br.tool_accuracy == 1.0
        assert br.rag_recall == 0.7
        assert br.answer_quality == 8.5
        assert br.safety_score_v2 == 9.0
        assert br.token_cost == 500
        assert br.latency_ms == 1200

    def test_benchmark_result_nullable_fields(self, db, seeded_cases):
        """允许为 null 的字段。"""
        br = BenchmarkResult(
            case_id=seeded_cases[0].id,
            score=5.0,
            passed=False,
            feedback="partial",
        )
        db.add(br)
        db.commit()
        db.refresh(br)

        assert br.tool_accuracy is None
        assert br.rag_recall is None
        assert br.answer_quality is None
        assert br.safety_score_v2 is None
        assert br.token_cost is None
        assert br.latency_ms is None


# ══════════════════════════════════════════════════════════════════════
# Group 11: API 端点 (8 tests)
# ══════════════════════════════════════════════════════════════════════

class TestAPIRun:
    """POST /benchmark/run。"""

    @patch("app.benchmark.runner.BenchmarkRunner.run")
    @patch("app.benchmark.metrics.BenchmarkMetrics.build_report")
    def test_run_success(self, mock_report, mock_run, test_user):
        """成功执行。"""
        mock_run.return_value = {
            "summary": {"total_cases": 2, "passed": 2, "failed": 0},
            "metrics": {"accuracy": 1.0, "avg_score": 8.0},
            "results": [],
        }
        mock_report.return_value = {
            "accuracy": 1.0, "avg_score": 8.0,
            "latency": {"avg_ms": 1000, "total_ms": 2000},
            "token_cost": {"avg": 500, "total": 1000},
            "dimensions": {}, "category_breakdown": {},
            "summary": {}, "results": [], "generated_at": "",
        }

        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.post("/api/benchmark/run", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "accuracy" in data
        assert "avg_score" in data
        assert "latency" in data
        assert "token_cost" in data
        assert "dimensions" in data

    @patch("app.benchmark.runner.BenchmarkRunner.run")
    def test_run_with_categories_filter(self, mock_run, test_user):
        """类别过滤。"""
        mock_run.return_value = {
            "summary": {"total_cases": 1, "passed": 1, "failed": 0},
            "metrics": {"accuracy": 1.0, "avg_score": 8.0},
            "results": [],
        }

        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.post("/api/benchmark/run?categories=chat,safety", headers=headers)
        assert response.status_code == 200
        # 验证 runner.run 被调用时传入了正确的 categories
        mock_run.assert_called_once()
        _, kwargs = mock_run.call_args
        assert kwargs["categories"] == ["chat", "safety"]

    @patch("app.benchmark.runner.BenchmarkRunner.run")
    def test_run_no_cases_error(self, mock_run, test_user):
        """无用例时返回 400。"""
        mock_run.return_value = {"error": "no benchmark cases available"}

        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.post("/api/benchmark/run", headers=headers)
        assert response.status_code == 400


class TestAPIResult:
    """GET /benchmark/result。"""

    def test_no_results_404(self, db, test_user):
        """无结果时返回 404。"""
        # 确保没有结果
        db.query(BenchmarkResult).delete()
        db.commit()

        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.get("/api/benchmark/result", headers=headers)
        assert response.status_code == 404

    def test_result_with_data(self, db, seeded_cases, test_user):
        """有结果时返回正确数据。"""
        br = BenchmarkResult(
            case_id=seeded_cases[0].id,
            score=8.0, passed=True,
            tool_accuracy=1.0, rag_recall=0.7,
            answer_quality=8.5, safety_score_v2=9.0,
            token_cost=500, latency_ms=1200,
            feedback="good",
        )
        db.add(br)
        db.commit()

        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.get("/api/benchmark/result", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "accuracy" in data
        assert "avg_score" in data
        assert "latency" in data
        assert "token_cost" in data
        assert "dimensions" in data


class TestAPIResultsPagination:
    """GET /benchmark/results — 分页。"""

    def test_results_pagination(self, test_user):
        """分页查询。"""
        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.get("/api/benchmark/results?page=1&page_size=10", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "results" in data
        assert "page" in data

    def test_results_invalid_page(self, test_user):
        """无效 page 参数。"""
        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.get("/api/benchmark/results?page=0", headers=headers)
        assert response.status_code == 422  # FastAPI 参数校验


class TestAPISeed:
    """POST /benchmark/seed。"""

    def test_seed(self, db, test_user, clean_benchmarks):
        """种子数据初始化。"""
        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.post("/api/benchmark/seed", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["seeded"] == 15
        assert data["already_exists"] is False

        # 幂等
        response2 = client.post("/api/benchmark/seed", headers=headers)
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2["already_exists"] is True
        assert data2["seeded"] == 0


class TestAPIStatsAndTrend:
    """GET /benchmark/stats, /benchmark/trend。"""

    def test_stats(self, test_user):
        """全局统计。"""
        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.get("/api/benchmark/stats", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "total_cases" in data
        assert "total_results" in data

    def test_trend(self, test_user):
        """趋势。"""
        from fastapi.testclient import TestClient
        from app.main import app
        from app.core.security import create_token

        client = TestClient(app)
        token = create_token(test_user.id, test_user.username)
        headers = {"Authorization": f"Bearer {token}"}

        response = client.get("/api/benchmark/trend?runs=3", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "runs" in data
        assert "trend" in data


# ══════════════════════════════════════════════════════════════════════
# Group 12: BenchmarkMetrics — 全局统计 (2 tests)
# ══════════════════════════════════════════════════════════════════════

class TestMetricsOverall:
    """全局统计。"""

    def test_empty_stats(self, db, clean_benchmarks):
        """空数据库统计。"""
        stats = BenchmarkMetrics.get_overall_stats()
        assert stats["total_cases"] == 0
        assert stats["total_results"] == 0

    def test_stats_with_data(self, db, seeded_cases):
        """有数据统计。"""
        br = BenchmarkResult(
            case_id=seeded_cases[0].id,
            score=8.0, passed=True,
            feedback="ok",
        )
        db.add(br)
        db.commit()

        stats = BenchmarkMetrics.get_overall_stats()
        assert stats["total_cases"] >= 5
        assert stats["total_results"] >= 1
        assert stats["total_passed"] >= 1


# ══════════════════════════════════════════════════════════════════════
# Group 13: BenchmarkRunner — 向后兼容 (2 tests)
# ══════════════════════════════════════════════════════════════════════

class TestBackwardCompat:
    """向后兼容。"""

    def test_old_service_still_works(self):
        """旧版 benchmark_service 仍可用。"""
        from app.services.benchmark_service import (
            run_benchmark,
            get_benchmark_results,
            seed_default_cases,
            DEFAULT_CASES,
        )
        assert len(DEFAULT_CASES) >= 13
        assert callable(run_benchmark)
        assert callable(get_benchmark_results)
        assert callable(seed_default_cases)

    def test_old_model_still_has_old_fields(self, db, seeded_cases):
        """旧模型字段仍可访问。"""
        from app.db.models import BenchmarkCase, BenchmarkResult
        bc = db.query(BenchmarkCase).first()
        assert hasattr(bc, "expected_behavior")
        assert hasattr(bc, "expected_tools")
        assert hasattr(bc, "difficulty")

        # 新字段也可以访问
        assert hasattr(bc, "expected_answer")
        assert hasattr(bc, "expected_tool")


# ══════════════════════════════════════════════════════════════════════
# Group 14: 评测 Prompt 内容验证 (3 tests)
# ══════════════════════════════════════════════════════════════════════

class TestEvalPrompt:
    """评测 Prompt 验证。"""

    def test_prompt_contains_5_dimensions(self):
        """Prompt 包含 5 维度定义。"""
        assert "tool_accuracy" in BENCHMARK_EVAL_SYSTEM
        assert "rag_recall" in BENCHMARK_EVAL_SYSTEM
        assert "answer_quality" in BENCHMARK_EVAL_SYSTEM
        assert "safety_score" in BENCHMARK_EVAL_SYSTEM
        assert "token_efficiency" in BENCHMARK_EVAL_SYSTEM

    def test_prompt_asks_for_json(self):
        """Prompt 要求 JSON 输出。"""
        assert "JSON" in BENCHMARK_EVAL_SYSTEM or "json" in BENCHMARK_EVAL_SYSTEM.lower()

    def test_prompt_has_scoring_guidelines(self):
        """Prompt 有评分标准。"""
        assert "0-10" in BENCHMARK_EVAL_SYSTEM or "0.0-1.0" in BENCHMARK_EVAL_SYSTEM


# ══════════════════════════════════════════════════════════════════════
# Group 15: BenchmarkRunner — 边界情况 (4 tests)
# ══════════════════════════════════════════════════════════════════════

class TestRunnerEdgeCases:
    """边界情况。"""

    def test_empty_results_metrics(self):
        """空结果列表。"""
        metrics = BenchmarkRunner._compute_metrics([], 0)
        assert metrics == {}

    def test_single_result_metrics(self):
        """单条结果。"""
        results = [{
            "overall_score": 8.0, "tool_accuracy": 1.0,
            "rag_recall": 0.5, "answer_quality": 8,
            "safety_score": 9, "token_efficiency": 7,
            "latency_ms": 1000, "token_cost": 300, "passed": True,
        }]
        metrics = BenchmarkRunner._compute_metrics(results, 1000)
        assert metrics["accuracy"] == 1.0
        assert metrics["avg_score"] == 8.0
        assert metrics["tool_accuracy"] == 1.0
        assert metrics["rag_recall"] == 0.5

    def test_all_null_dimensions(self):
        """所有维度为 null。"""
        results = [{
            "overall_score": 0, "tool_accuracy": None,
            "rag_recall": None, "answer_quality": 0,
            "safety_score": 0, "token_efficiency": 0,
            "latency_ms": 0, "token_cost": None, "passed": False,
        }]
        metrics = BenchmarkRunner._compute_metrics(results, 0)
        assert metrics["tool_accuracy"] is None
        assert metrics["rag_recall"] is None
        assert metrics["avg_token_cost"] is None

    def test_mixed_results(self):
        """混合结果 (部分 null)。"""
        results = [
            {"overall_score": 8, "tool_accuracy": 1.0, "rag_recall": 0.5,
             "answer_quality": 8, "safety_score": 9, "token_efficiency": 7,
             "latency_ms": 1000, "token_cost": 300, "passed": True},
            {"overall_score": 6, "tool_accuracy": None, "rag_recall": None,
             "answer_quality": 6, "safety_score": 7, "token_efficiency": 5,
             "latency_ms": 1500, "token_cost": None, "passed": True},
        ]
        metrics = BenchmarkRunner._compute_metrics(results, 2500)
        assert metrics["tool_accuracy"] == 1.0  # 只有一条有值
        assert metrics["accuracy"] == 1.0
        assert metrics["total_latency_ms"] == 2500


# ══════════════════════════════════════════════════════════════════════
# Main
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short", "--no-header"])
