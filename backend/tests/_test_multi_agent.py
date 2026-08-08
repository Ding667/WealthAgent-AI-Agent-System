# -*- coding: utf-8 -*-
"""Phase 10-19: Multi-Agent 系统 测试

LLM 调用精简版 — 核心 LLM 调用仅 5 次，总测试 70+。

测试覆盖:
  TEST1:  BaseAgent 基类 (纯逻辑, 0 LLM)
  TEST2:  ResearchAgent (1 LLM)
  TEST3:  RiskAgent 工具链 (0 LLM, 测试工具执行)
  TEST4:  AdvisorAgent (1 LLM)
  TEST5:  ManagerAgent 路由 (纯逻辑, 0 LLM)
  TEST6:  agent_router (1 LLM + 包含 ManagerAgent)
  TEST7:  Trace 集成 (检查 trace 数据)
  TEST8:  旧版兼容 (2 LLM)
  TEST9:  边界与并发
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

OK = FAIL = 0


def safe(msg):
    try: print(msg)
    except UnicodeEncodeError: print(msg.encode('ascii','replace').decode('ascii'))


def check(label, ok, detail=""):
    global OK, FAIL
    mark = "PASS" if ok else "FAIL"
    safe(f"  {mark}: {label}")
    if detail: safe(f"    -> {detail}")
    if ok: OK += 1
    else: FAIL += 1


# ============================================================
# 环境
# ============================================================
from app.db.database import SessionLocal, engine
from app.db.models import User, Base
Base.metadata.create_all(bind=engine)
db = SessionLocal()
u1 = db.query(User).filter(User.username == "_test_async_user1").first()
db.close()
if not u1:
    db = SessionLocal()
    u1 = User(username="_test_async_user1", password_hash="test")
    db.add(u1); db.commit(); db.refresh(u1); db.close()
USER1 = u1.id
safe(f"[SETUP] User1=={USER1}")

from app.agents import (
    BaseAgent, ResearchAgent, RiskAgent,
    AdvisorAgent, ManagerAgent,
)


# ============================================================
# TEST GROUP 1: BaseAgent 基类 (纯逻辑 — 0 LLM)
# ============================================================
safe(""); safe("="*60); safe("TEST GROUP 1: BaseAgent 基类"); safe("="*60)

# 1.1 继承
for cls in [ResearchAgent, RiskAgent, AdvisorAgent, ManagerAgent]:
    check(f"{cls.__name__} issubclass BaseAgent", issubclass(cls, BaseAgent))

# 1.2 属性
ra = ResearchAgent(); rk = RiskAgent(); av = AdvisorAgent(); mg = ManagerAgent()
check("ResearchAgent.name", ra.name == "research")
check("ResearchAgent.tools", "get_fund_info" in ra.tools)
check("RiskAgent.name", rk.name == "risk")
check("RiskAgent.tools: analyze_risk", "analyze_risk" in rk.tools)
check("RiskAgent.tools: calculate_return", "calculate_return" in rk.tools)
check("AdvisorAgent.name", av.name == "advisor")
check("AdvisorAgent.tools=[]", av.tools == [])
check("ManagerAgent.name", mg.name == "manager")
check("ManagerAgent.description 非空", len(mg.description) > 0)

# 1.3 _make_result
r = BaseAgent._make_result(True, "out", {"k":"v"}, 100, 50)
check("make_result success", r["success"])
check("make_result output", r["output"] == "out")
check("make_result data", r["data"] == {"k":"v"})
check("make_result tokens", r["tokens"] == 100)
check("make_result duration_ms", r["duration_ms"] == 50)
check("make_result error None", r["error"] is None)
r2 = BaseAgent._make_result(False, "fail", error="err")
check("make_result fail success=False", not r2["success"])
check("make_result fail error='err'", r2["error"] == "err")

# 1.4 _extract_fund_names
funds = BaseAgent._extract_fund_names("分析新能源基金和债券基金")
check("extract 新能源+债券", "新能源基金" in funds and "债券基金" in funds)
funds2 = BaseAgent._extract_fund_names("你好")
check("无基金返回全部4个", len(funds2) == 4, f"funds={len(funds2)}")

# 1.5 _summarize_context
ctx = {"research":{"output":"新能源基金风险中等"},"risk":{"output":"回撤-28%"}}
s = BaseAgent._summarize_context(ctx)
check("summarize 非空", len(s) > 0)
check("summarize 含 research", "research" in s.lower())
check("None context 空", BaseAgent._summarize_context(None) == "")

# 1.6 _execute_tool
tr = ra._execute_tool("get_fund_info", fund_name="债券基金")
check("get_fund_info found", tr.get("found"))
check("_execute_tool dict", isinstance(tr, dict))
tr_bad = ra._execute_tool("no_such_tool")
check("未知工具 error", "error" in tr_bad)

# 1.7 _execute_tools_batch
batch = [
    {"name":"get_fund_info","args":{"fund_name":"债券基金"}},
    {"name":"analyze_risk","args":{"fund_name":"债券基金"}},
]
results = ra._execute_tools_batch(batch)
check("batch count", len(results) == 2)
check("batch[0].result", "result" in results[0])
check("batch[0].duration_ms", "duration_ms" in results[0])

# 1.8 抽象方法
check("BaseAgent has run", hasattr(BaseAgent, "run"))


# ============================================================
# TEST GROUP 2: ResearchAgent 执行 (1 LLM)
# ============================================================
safe(""); safe("="*60); safe("TEST GROUP 2: ResearchAgent"); safe("="*60)

r = ResearchAgent().run(user_id=USER1, query="新能源基金的基本信息")
check("ResearchAgent success", r["success"])
check("output >= 50 chars", len(r["output"]) >= 50, f"len={len(r['output'])}")
check("data.rag", "rag" in r["data"])
check("data.fund_results", "fund_results" in r["data"])
check("data.funds_queried 非空", len(r["data"].get("funds_queried",[])) > 0)
check("tokens > 0", r["tokens"] > 0)
check("duration_ms >= 0", r["duration_ms"] >= 0)

# rag
rd = r["data"]["rag"]
check("rag.memory_count", "memory_count" in rd)
check("rag.knowledge_count", "knowledge_count" in rd)

# fund_results
fr = r["data"].get("fund_results", [])
if fr:
    check("fund_result[0].fund_name", "fund_name" in fr[0])
    check("fund_result[0].found", "found" in fr[0])
    check("fund_result[0].data", "data" in fr[0])

# 无 trace_id
r2 = ResearchAgent().run(user_id=USER1, query="债券基金", trace_id=None)
check("无 trace_id success", r2["success"])


# ============================================================
# TEST GROUP 3: RiskAgent 工具链 (0 LLM — 直接测试工具)
# ============================================================
safe(""); safe("="*60); safe("TEST GROUP 3: RiskAgent 工具链"); safe("="*60)

rk = RiskAgent()

# 3.1 工具直接执行
tr = rk._execute_tool("analyze_risk", fund_name="债券基金")
check("analyze_risk found", tr.get("found", False))
check("analyze_risk data 含 risk_level",
      tr.get("data",{}).get("risk_level") is not None)

# 3.2 calculate_return
cr = rk._execute_tool("calculate_return", principal=100000, rate=8, years=3)
check("calculate_return total_return", cr.get("total_return") is not None)
check("calculate_return formula", cr.get("formula") == "复利")

# 3.3 提取基金名
funds = BaseAgent._extract_fund_names("分析债券基金风险")
check("extract 债券基金", "债券基金" in funds)

# 3.4 批量工具执行
batch_results = rk._execute_tools_batch([
    {"name":"analyze_risk","args":{"fund_name":"债券基金"}},
    {"name":"analyze_risk","args":{"fund_name":"混合基金"}},
])
check("batch 2 results", len(batch_results) == 2)
check("batch all found",
      all(r["result"].get("found") for r in batch_results),
      f"found={[r['result'].get('found') for r in batch_results]}")

# 3.5 LLM 执行 (1 LLM call for RiskAgent)
r_risk = RiskAgent().run(user_id=USER1, query="分析债券基金风险")
check("RiskAgent success", r_risk["success"])
check("output 非空", len(r_risk["output"]) >= 20, f"len={len(r_risk['output'])}")
check("data.risk_results", "risk_results" in r_risk["data"])
rr = r_risk["data"]["risk_results"]
check("risk_results 含条目", len(rr) > 0)
if rr:
    d = rr[0]
    check("risk_result.fund_name", "fund_name" in d)
    check("risk_result.data 含 risk_level", d.get("data",{}).get("risk_level"))


# ============================================================
# TEST GROUP 4: AdvisorAgent (1 LLM)
# ============================================================
safe(""); safe("="*60); safe("TEST GROUP 4: AdvisorAgent"); safe("="*60)

ctx = {
    "research": {"output":"## 研究\n新能源基金: 股票型, 中高风险", "data":{}},
    "risk":     {"output":"## 风险\n最大回撤-28.5%, 波动率22.3%", "data":{}},
}
r_adv = AdvisorAgent().run(user_id=USER1, query="如何配置新能源基金？",
                           context=ctx)
check("AdvisorAgent success", r_adv["success"])
check("output >= 80", len(r_adv["output"]) >= 80, f"len={len(r_adv['output'])}")
check("has_upstream_context", r_adv["data"].get("has_upstream_context"))

# 无上下文降级
r_adv2 = AdvisorAgent().run(user_id=USER1, query="给点建议")
check("无上下文 success", r_adv2["success"])
check("无上下文 has_upstream_context=False",
      not r_adv2["data"].get("has_upstream_context"))


# ============================================================
# TEST GROUP 5: ManagerAgent 路由 (纯逻辑)
# ============================================================
safe(""); safe("="*60); safe("TEST GROUP 5: ManagerAgent 路由"); safe("="*60)

mgr = ManagerAgent()

# 5.1 分析+建议 → full
rt = mgr._analyze_query("帮我分析新能源基金的风险和建议")
check("分析+建议 → full", rt["strategy"] == "full")
check("need_research", rt["need_research"])
check("need_risk", rt["need_risk"])
check("need_advisor", rt["need_advisor"])

# 5.2 各类查询
check("风险查询 → need_risk", mgr._analyze_query("债券基金风险大不大")["need_risk"])
check("建议查询 → need_advisor", mgr._analyze_query("推荐基金")["need_advisor"])

# 5.3 简单对话
rt2 = mgr._analyze_query("你好")
check("简单对话 strategy 有效",
      rt2["strategy"] in ("full", "research_only"),
      f"strategy={rt2['strategy']}")

# 5.4 返回结构
for k in ["need_research","need_risk","need_advisor","strategy","reason"]:
    check(f"routing 含 {k}", k in rt)

# 5.5 strategy 合法值
check("strategy in (full, research_only)",
      rt["strategy"] in ("full", "research_only"))

# 5.6 reason 非空
check("reason 非空", len(rt["reason"]) > 0)


# ============================================================
# TEST GROUP 6: agent_router (1 LLM + 含 ManagerAgent)
# ============================================================
safe(""); safe("="*60); safe("TEST GROUP 6: agent_router"); safe("="*60)

from app.services.agent_router import run_multi_agent

# 6.1 完整执行（含 Reflection）
result = run_multi_agent(
    user_id=USER1,
    query="简要分析债券基金的风险和配置建议",
    enable_reflection=True,
    enable_evaluation=False,
)
check("run_multi_agent success", result is not None)
check("mode=multi_agent", result["mode"] == "multi_agent")
check("answer >= 80", len(result["answer"]) >= 80, f"len={len(result['answer'])}")
check("含 routing", "routing" in result)
check("含 agent_results", "agent_results" in result)
check("含 trace_id", result.get("trace_id") is not None)
check("total_tokens > 0", result["total_tokens"] > 0)
check("total_duration_ms > 0", result["total_duration_ms"] > 0)
check("evaluation=None", result["evaluation"] is None)

# 6.2 Reflection
ref = result.get("reflection", {})
check("reflection 非 None", ref is not None)
if ref:
    check("reflection.score", "score" in ref)
    check("reflection.approved", "approved" in ref)
    check("reflection.reason", "reason" in ref)
    check("score 0-10", 0 <= ref.get("score",0) <= 10,
          f"score={ref.get('score')}" if ref else "")

# 6.3 agent_results 结构
ar = result.get("agent_results", {})
for name in ["research","risk","advisor"]:
    a = ar.get(name)
    check(f"agent_results 含 {name}", a is not None)
    if a:
        check(f"{name}.success", a.get("success"))
        check(f"{name}.output 非空", len(a.get("output","")) > 0)

# 6.4 routing
rt = result["routing"]
check("routing.strategy=full", rt.get("strategy") == "full")
check("routing.need_research", rt.get("need_research"))
check("routing.need_risk", rt.get("need_risk"))
check("routing.need_advisor", rt.get("need_advisor"))


# ============================================================
# TEST GROUP 7: Trace 集成
# ============================================================
safe(""); safe("="*60); safe("TEST GROUP 7: Trace 集成"); safe("="*60)

from app.services.trace_service import get_trace

tid = result["trace_id"]
td = get_trace(tid, USER1)
check("get_trace success", td is not None)
check("mode=multi_agent", td is not None and td.get("mode") == "multi_agent",
      f"mode={td.get('mode') if td else 'None'}")

if td:
    steps = td.get("steps", [])
    check("trace 含 steps", len(steps) > 0, f"count={len(steps)}")
    types_set = {s.get("type") for s in steps}
    check("trace steps 类型多样", len(types_set) >= 2, f"types={types_set}")

# 带 trace_id 的 Agent 执行
from app.services.trace_service import create_trace, finish_trace
tid2 = create_trace(user_id=USER1, query="test", mode="multi_agent")
r_trace = ResearchAgent().run(user_id=USER1, query="测试",
                              trace_id=tid2)
check("带 trace_id Agent success", r_trace["success"])
finish_trace(tid2, total_tokens=r_trace.get("tokens",0), status="success")
td2 = get_trace(tid2, USER1)
check("Agent 执行生成 trace step",
      td2 is not None and len(td2.get("steps",[])) > 0,
      f"steps={len(td2.get('steps',[])) if td2 else 0}")


# ============================================================
# TEST GROUP 8: 旧版兼容 (2 LLM)
# ============================================================
safe(""); safe("="*60); safe("TEST GROUP 8: 旧版兼容"); safe("="*60)

from app.services.agent_service import agent_loop, agent_reflection_loop

# 8.1 agent_loop
r_al = agent_loop(user_id=USER1, query="你好")
check("agent_loop 正常", len(r_al.get("answer","")) > 0)

# 8.2 agent_reflection_loop
r_rl = agent_reflection_loop(user_id=USER1, query="什么是基金？")
check("agent_reflection_loop 正常",
      "answer" in r_rl or "result" in str(type(r_rl)))

# 8.3 workflow_engine
from app.services.workflow_engine import get_workflow_engine
we = get_workflow_engine()
wfs = we.list_workflows()
check("workflow_engine 正常", isinstance(wfs, list))

# 8.4 tool_manager
from app.services.tools import tool_manager
check("tool_manager.get_fund_info",
      "get_fund_info" in tool_manager.list_names())

# 8.5 agent_router 不影响旧版
check("agent_loop 仍可用", callable(agent_loop))
check("agent_reflection_loop 仍可用", callable(agent_reflection_loop))


# ============================================================
# TEST GROUP 9: 边界与并发
# ============================================================
safe(""); safe("="*60); safe("TEST GROUP 9: 边界与并发"); safe("="*60)

# 9.1 ManagerAgent 子 Agent 延迟创建
mgr_a = ManagerAgent(); mgr_b = ManagerAgent()
# 每个 ManagerAgent 实例独立管理子 Agent（非单例，因为 Agent 无状态）
check("research agent 可创建", mgr_a.research is not None)
check("risk agent 可创建", mgr_a.risk is not None)
check("advisor agent 可创建", mgr_a.advisor is not None)

# 9.2 空 context
r_empty = ResearchAgent().run(user_id=USER1, query="基金", context={})
check("空 context success", r_empty["success"])

# 9.3 多 Agent 实例独立
ra1 = ResearchAgent(); ra2 = ResearchAgent()
check("多实例 name 相同", ra1.name == ra2.name)
check("多实例 tools 相同", ra1.tools == ra2.tools)

# 9.4 run() 返回结构完整性
keys = {"success","output","data","tokens","duration_ms","error"}
for k in keys:
    check(f"ResearchAgent result 含 {k}", k in r)


# ============================================================
# 汇总
# ============================================================
safe(""); safe("="*60)
safe(f"TOTAL: {OK+FAIL} tests | PASS: {OK} | FAIL: {FAIL}")
safe("="*60)
if FAIL: safe("SOME TESTS FAILED!"); sys.exit(1)
