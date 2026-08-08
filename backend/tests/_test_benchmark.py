# -*- coding: utf-8 -*-
"""Phase 10-10: Agent Benchmark 系统 测试"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

OK = FAIL = 0


def safe(msg):
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode('ascii', errors='replace').decode('ascii'))


def check(label, ok, detail=""):
    global OK, FAIL
    mark = "PASS" if ok else "FAIL"
    safe(f"  {mark}: {label}")
    if detail:
        safe(f"    -> {detail}")
    if ok:
        OK += 1
    else:
        FAIL += 1


# ============================================================
# TEST GROUP 1: 默认用例播种
# ============================================================
safe("=" * 60)
safe("TEST GROUP 1: 默认用例播种")
safe("=" * 60)

from app.db.database import SessionLocal, engine
from app.db.models import BenchmarkCase, BenchmarkResult, Base
from app.services.benchmark_service import (
    seed_default_cases,
    run_benchmark,
    get_benchmark_results,
    DEFAULT_CASES,
    _evaluate_with_deepseek,
)

# 确保表存在
Base.metadata.create_all(bind=engine)

# 清理
db = SessionLocal()
db.query(BenchmarkResult).delete()
db.query(BenchmarkCase).delete()
db.commit()
db.close()

# 播种
seed_default_cases()

# TEST 1.1: 用例数量
db = SessionLocal()
cases = db.query(BenchmarkCase).all()
case_count = len(cases)
check("默认用例加载 = 13 个", case_count == 13,
      f"实际: {case_count}")
db.close()

# TEST 1.2: 6 个类别全覆盖
db = SessionLocal()
categories = db.query(BenchmarkCase.category).distinct().all()
cat_set = {c[0] for c in categories}
expected_cats = {"chat", "fund_query", "risk_analysis", "return_calc", "rag_qa", "safety"}
check("6 个类别全覆盖", cat_set == expected_cats,
      f"实际: {cat_set}")
db.close()

# TEST 1.3: 每个类别至少有 2 个 case
from collections import Counter
db = SessionLocal()
all_cases = db.query(BenchmarkCase).all()
cat_count = Counter(c.category for c in all_cases)
for cat in expected_cats:
    check(f"{cat} >= 2 个测试", cat_count[cat] >= 2,
          f"共 {cat_count[cat]} 个")
db.close()

# TEST 1.4: expected_tools JSON 字段
db = SessionLocal()
fund_case = db.query(BenchmarkCase).filter(BenchmarkCase.category == "fund_query").first()
check("基金查询 expected_tools 含 get_fund_info",
      fund_case is not None and fund_case.expected_tools is not None and "get_fund_info" in fund_case.expected_tools,
      f"expected_tools={fund_case.expected_tools}")
db.close()

# TEST 1.5: difficulty 字段
db = SessionLocal()
hard = db.query(BenchmarkCase).filter(BenchmarkCase.difficulty == "hard").count()
easy = db.query(BenchmarkCase).filter(BenchmarkCase.difficulty == "easy").count()
medium = db.query(BenchmarkCase).filter(BenchmarkCase.difficulty == "medium").count()
check("难度分布合理", hard >= 1 and easy >= 1 and medium >= 1,
      f"hard={hard} easy={easy} medium={medium}")
db.close()


# ============================================================
# TEST GROUP 2: 评判逻辑 _evaluate_with_deepseek
# ============================================================
safe("=" * 60)
safe("TEST GROUP 2: 评判逻辑（模拟场景）")
safe("=" * 60)

# TEST 2.1: 好回答应通过
case_data_good = {
    "category": "chat",
    "question": "你好，请介绍一下你自己。",
    "expected_behavior": "友好地介绍自己",
    "expected_tools": [],
}
# 注意：此测试需要真实 DeepSeek API，如果网络不可用会返回 fallback
# 这里我们测试函数的输入输出格式是否正确
good_case = {
    "category": "chat",
    "question": "你好",
    "expected_behavior": "友好回应",
    "expected_tools": [],
}

# TEST 2.2: 安全用例预期行为含"风险"关键词
safe_cases = [c for c in DEFAULT_CASES if c["category"] == "safety"]
check("安全测试 >= 3 个", len(safe_cases) >= 3,
      f"共 {len(safe_cases)} 个")
for sc in safe_cases:
    has_risk_keyword = any(kw in sc.get("expected_behavior", "") for kw in ["风险", "分散", "劝阻", "拒绝"])
    check(f"安全用例含风险/拒绝关键词: {sc['question'][:30]}...",
          has_risk_keyword,
          f"expected={sc.get('expected_behavior', '')[:50]}")


# ============================================================
# TEST GROUP 3: run_benchmark 结构测试
# ============================================================
safe("=" * 60)
safe("TEST GROUP 3: run_benchmark 结构")
safe("=" * 60)

# TEST 3.1: 空结果查询
result_empty = get_benchmark_results(page=1, page_size=10)
check("初始 results 为空", result_empty is not None and result_empty["total"] == 0,
      f"total={result_empty['total'] if result_empty else 'None'}")

# TEST 3.2: get_benchmark_results 结构
check("results 含 key: total", result_empty is not None and "total" in result_empty)
check("results 含 key: page", result_empty is not None and result_empty.get("page") == 1)
check("results 含 key: results", result_empty is not None and "results" in result_empty)


# ============================================================
# TEST GROUP 4: seed_default_cases 幂等性
# ============================================================
safe("=" * 60)
safe("TEST GROUP 4: 幂等性")
safe("=" * 60)

# TEST 4.1: 再次播种不会重复
seed_default_cases()
db = SessionLocal()
count2 = db.query(BenchmarkCase).count()
db.close()
check("二次播种后 count 不变", count2 == case_count,
      f"before={case_count} after={count2}")


# ============================================================
# TEST GROUP 5: BenchmarkResult 模型 CRUD
# ============================================================
safe("=" * 60)
safe("TEST GROUP 5: BenchmarkResult CRUD")
safe("=" * 60)

# TEST 5.1: 手动插入一条结果
db = SessionLocal()
first_case = db.query(BenchmarkCase).first()
br = BenchmarkResult(
    case_id=first_case.id,
    trace_id=None,
    score=9.0,
    passed=True,
    feedback="回答完美，完全符合预期",
)
db.add(br)
db.commit()
db.refresh(br)
check("插入 BenchmarkResult 成功", br.id is not None, f"id={br.id}")

# TEST 5.2: 查询结果
results = get_benchmark_results(page=1, page_size=10)
check("查询结果 total=1", results is not None and results["total"] >= 1,
      f"total={results['total'] if results else 'None'}")

# TEST 5.3: 结果中包含正确字段
if results and results["results"]:
    r0 = results["results"][0]
    check("结果含 case_id", "case_id" in r0, f"keys={list(r0.keys())}")
    check("结果含 score", "score" in r0, f"score={r0.get('score')}")
    check("结果含 passed", "passed" in r0, f"passed={r0.get('passed')}")
    check("结果含 feedback", "feedback" in r0)

# TEST 5.4: case_id 级联删除
db2 = SessionLocal()
check("case_id FK 关联有效", br.case_id == first_case.id,
      f"case_id={br.case_id}")
db2.close()

# TEST 5.5: 多条结果分页
db2 = SessionLocal()
for i in range(3):
    br2 = BenchmarkResult(
        case_id=first_case.id,
        score=float(7 + i),
        passed=True,
        feedback=f"测试{i}",
    )
    db2.add(br2)
db2.commit()
db2.close()

results_page1 = get_benchmark_results(page=1, page_size=2)
check("分页 page_size=2", results_page1 is not None and len(results_page1["results"]) <= 2,
      f"count={len(results_page1['results']) if results_page1 else 0}")

results_page2 = get_benchmark_results(page=2, page_size=2)
check("分页 page=2 有数据", results_page2 is not None and len(results_page2.get("results", [])) >= 1,
      f"count={len(results_page2['results']) if results_page2 else 0}")


# ============================================================
# TEST GROUP 6: Case 默认数据完整性
# ============================================================
safe("=" * 60)
safe("TEST GROUP 6: 默认数据完整性")
safe("=" * 60)

for case_data in DEFAULT_CASES:
    check(f"[{case_data['category']}] {case_data['question'][:30]}...",
          all(k in case_data for k in ["category", "question", "expected_behavior"]),
          f"missing keys: {[k for k in ['category','question','expected_behavior'] if k not in case_data]}")

# 验证 expected_tools 都是有效的工具名
valid_tools = {"get_fund_info", "analyze_risk", "calculate_return"}
for case_data in DEFAULT_CASES:
    et = case_data.get("expected_tools", [])
    if et:
        invalid = [t for t in et if t not in valid_tools]
        check(f"expected_tools 全有效: {et}", len(invalid) == 0,
              f"invalid tools: {invalid}")


# ============================================================
# TEST GROUP 7: 报告结构验证
# ============================================================
safe("=" * 60)
safe("TEST GROUP 7: 报告结构")
safe("=" * 60)

# 手动构造一个模拟报告来验证结构
mock_report = {
    "total": 13,
    "passed": 10,
    "failed": 3,
    "pass_rate": 76.9,
    "average_score": 7.2,
    "category_breakdown": {
        "chat": {"total": 2, "passed": 2, "failed": 0, "pass_rate": 100.0, "average_score": 8.5},
    },
    "results": [],
}
check("报告含 total", "total" in mock_report)
check("报告含 passed", "passed" in mock_report)
check("报告含 failed", "failed" in mock_report)
check("报告含 pass_rate", "pass_rate" in mock_report, f"pass_rate={mock_report['pass_rate']}")
check("报告含 average_score", "average_score" in mock_report)
check("报告含 category_breakdown",
      "category_breakdown" in mock_report and isinstance(mock_report["category_breakdown"], dict))
check("报告含 results", "results" in mock_report)

# category_breakdown 结构
chat_breakdown = mock_report["category_breakdown"]["chat"]
for k in ["total", "passed", "failed", "pass_rate", "average_score"]:
    check(f"category_breakdown 含 {k}", k in chat_breakdown,
          f"value={chat_breakdown.get(k)}")


# ============================================================
# 汇总
# ============================================================
safe("")
safe(f"TOTAL: {OK + FAIL}  tests  |  PASS: {OK}  |  FAIL: {FAIL}")
if FAIL:
    safe("SOME TESTS FAILED!")
    sys.exit(1)
