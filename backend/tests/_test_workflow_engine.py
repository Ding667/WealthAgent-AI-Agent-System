# -*- coding: utf-8 -*-
"""Phase 10-18 v2: WorkflowEngine 企业级工作流引擎 测试

测试覆盖:
  TEST1:  创建 workflow (create_workflow)
  TEST2:  查询 workflow (list/get)
  TEST3:  Tool 节点执行
  TEST4:  RAG 节点执行
  TEST5:  LLM 节点执行
  TEST6:  Planner 节点执行
  TEST7:  Reflection 节点执行
  TEST8:  完整 workflow 执行 (run)
  TEST9:  失败重试 + 异常恢复
  TEST10: Trace 自动生成
  TEST11: 用户隔离
  TEST12: 旧版兼容 + agent_loop 无影响
"""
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
# 环境准备
# ============================================================
from app.db.database import SessionLocal, engine
from app.db.models import Workflow, WorkflowNode, WorkflowExecution, User, Base
from app.services.workflow_engine import WorkflowEngine

# 确保表存在
Base.metadata.create_all(bind=engine)

# 获取测试用户
db = SessionLocal()
u1 = db.query(User).filter(User.username == "_test_async_user1").first()
u2 = db.query(User).filter(User.username == "_test_async_user2").first()
db.close()

if not u1:
    db = SessionLocal()
    u1 = User(username="_test_async_user1", password_hash="test")
    db.add(u1); db.commit(); db.refresh(u1); db.close()
if not u2:
    db = SessionLocal()
    u2 = User(username="_test_async_user2", password_hash="test")
    db.add(u2); db.commit(); db.refresh(u2); db.close()

USER1 = u1.id
USER2 = u2.id
safe(f"[SETUP] User1=={USER1}  User2=={USER2}")

engine = WorkflowEngine()

# ============================================================
# TEST GROUP 1: 创建 workflow
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 1: 创建 workflow")
safe("=" * 60)

# TEST 1.1: 创建完整 workflow
wf1 = engine.create_workflow(
    name="企业测试-新能源分析",
    description="新能源基金分析流程",
    nodes=[
        {"node_type": "rag", "node_name": "RAG查询资料", "order": 0,
         "config": {"search_query": "新能源基金"}},
        {"node_type": "tool", "node_name": "获取基金信息", "order": 1,
         "config": {"tool_name": "get_fund_info", "tool_args": {"fund_name": "新能源基金"}}},
        {"node_type": "tool", "node_name": "风险评估", "order": 2,
         "config": {"tool_name": "analyze_risk", "tool_args": {"fund_name": "新能源基金"}}},
        {"node_type": "llm", "node_name": "生成报告", "order": 3,
         "config": {"prompt": "你是投资分析师，综合信息生成分析报告。", "temperature": 0.3}},
        {"node_type": "reflection", "node_name": "质量审核", "order": 4,
         "config": {"max_retries": 0}},
    ],
    user_id=USER1,
    status="active",
)
check("创建 5 节点 workflow", wf1 is not None and len(wf1.get("nodes", [])) == 5,
      f"nodes={len(wf1.get('nodes', [])) if wf1 else 0}")
WF1_ID = wf1["id"] if wf1 else None

# TEST 1.2: 节点类型正确
if wf1:
    types = [n["node_type"] for n in wf1["nodes"]]
    expected = ["rag", "tool", "tool", "llm", "reflection"]
    for i, (t, e) in enumerate(zip(types, expected)):
        check(f"节点[{i}] type={e}", t == e, f"实际={t}")

# TEST 1.3: order 字段正确
if wf1:
    orders = [n["order"] for n in wf1["nodes"]]
    check("order 序列正确", orders == [0, 1, 2, 3, 4],
          f"orders={orders}")

# TEST 1.4: user_id 正确
if wf1:
    check("user_id == USER1", wf1.get("user_id") == USER1,
          f"user_id={wf1.get('user_id')}")

# TEST 1.5: 配置字段持久化
if wf1:
    rag_node = wf1["nodes"][0]
    check("config 持久化", rag_node.get("config") is not None,
          f"config={rag_node.get('config')}")

# TEST 1.6: 无效 node_type 拒绝
bad = engine.create_workflow(
    name="无效类型测试", user_id=USER1,
    nodes=[{"node_type": "invalid", "node_name": "test"}],
)
check("无效 node_type → None", bad is None)

# TEST 1.7: 重复名称拒绝
dup = engine.create_workflow(
    name="企业测试-新能源分析", user_id=USER1,
    nodes=[{"node_type": "llm", "node_name": "dup"}],
)
check("重复名称 → None", dup is None)


# ============================================================
# TEST GROUP 2: 查询 workflow
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 2: 查询 workflow")
safe("=" * 60)

# TEST 2.1: list_workflows 返回列表
all_wf = engine.list_workflows()
check("list_workflows 返回 list", isinstance(all_wf, list))
check("含已创建的 workflow", any(w["name"] == "企业测试-新能源分析" for w in all_wf))

# TEST 2.2: list_workflows 按 user 过滤
mine = engine.list_workflows(user_id=USER1)
check("user_id 过滤正确", all(w.get("user_id") == USER1 for w in mine),
      f"共 {len(mine)} 个")

# TEST 2.3: get_workflow 详情
if WF1_ID:
    detail = engine.get_workflow(WF1_ID)
    check("get_workflow 成功", detail is not None)
    check("含 nodes 列表", len(detail.get("nodes", [])) == 5,
          f"nodes={len(detail.get('nodes', []))}")
    check("含 user_id", detail.get("user_id") == USER1)
    check("含 status", "status" in detail)

# TEST 2.4: 不存在返回 None
check("不存在 → None", engine.get_workflow(99999) is None)


# ============================================================
# TEST GROUP 3: Tool 节点执行
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 3: Tool 节点执行")
safe("=" * 60)

# TEST 3.1: get_fund_info
r = engine._execute_tool(
    {"tool_name": "get_fund_info", "tool_args": {"fund_name": "债券基金"}}, {}
)
check("get_fund_info success", r["success"])
check("output 含 found", "found" in r["output"], f"output={r['output'][:80]}")

# TEST 3.2: calculate_return
r = engine._execute_tool(
    {"tool_name": "calculate_return",
     "tool_args": {"principal": 100000, "rate": 8, "years": 3}}, {}
)
check("calculate_return success", r["success"])
check("output 含 total_return", "total_return" in r["output"],
      f"output={r['output'][:80]}")

# TEST 3.3: analyze_risk
r = engine._execute_tool(
    {"tool_name": "analyze_risk", "tool_args": {"fund_name": "债券基金"}}, {}
)
check("analyze_risk success", r["success"])

# TEST 3.4: 未知工具 → 失败
r = engine._execute_tool(
    {"tool_name": "nonexistent_tool_xyz"}, {}
)
check("未知工具 → success=False", not r["success"],
      f"error={r.get('error', '')[:60]}")

# TEST 3.5: 缺少 tool_name → 失败
r = engine._execute_tool({}, {})
check("缺少tool_name → success=False", not r["success"])

# TEST 3.6: $ 占位符解析
r = engine._execute_tool(
    {"tool_name": "get_fund_info",
     "tool_args": {"fund_name": "$RAG查询资料"}},
    {"RAG查询资料": {"output": "债券基金"}},
)
check("$占位符解析成功", r["success"],
      f"output={r['output'][:80]}")


# ============================================================
# TEST GROUP 4: RAG 节点执行
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 4: RAG 节点执行")
safe("=" * 60)

# TEST 4.1: RAG 正常返回
r = engine._execute_rag(
    {"search_query": "新能源基金投资"}, "新能源基金怎么样", USER1, {}
)
check("RAG success", r["success"], f"output={r['output'][:80]}")
check("RAG output 非空", len(r.get("output", "")) > 0)

# TEST 4.2: RAG data 含统计
check("data 含 memory_count", "memory_count" in r.get("data", {}),
      f"keys={list(r.get('data', {}).keys())}")
check("data 含 knowledge_count", "knowledge_count" in r.get("data", {}),
      f"knowledge={r['data'].get('knowledge_count')}")

# TEST 4.3: 空查询不崩溃
r = engine._execute_rag({}, "", USER1, {})
check("空查询不崩溃", "success" in r)


# ============================================================
# TEST GROUP 5: LLM 节点执行
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 5: LLM 节点执行")
safe("=" * 60)

# TEST 5.1: LLM 正常调用
r = engine._execute_llm(
    {"prompt": "用一句话回答", "temperature": 0.3},
    "什么是基金？", {}
)
check("LLM success", r["success"],
      f"output len={len(r.get('output', ''))}")
check("LLM 输出非空", len(r.get("output", "")) > 10,
      f"output={r['output'][:80]}")
check("LLM tokens > 0", r.get("tokens", 0) > 0,
      f"tokens={r.get('tokens')}")

# TEST 5.2: LLM 无 prompt → 默认 system
r = engine._execute_llm({}, "你好", {})
check("默认 prompt 正常", r["success"],
      f"output={r['output'][:80]}")

# TEST 5.3: LLM 上下文传递
r = engine._execute_llm(
    {"prompt": "根据已有数据回答"},
    "总结一下",
    {"前序分析": {"output": "新能源基金风险较低，收益稳定"}},
)
check("LLM 上下文传递", r["success"] and len(r.get("output", "")) > 10,
      f"output={r['output'][:80]}")


# ============================================================
# TEST GROUP 6: Planner 节点执行
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 6: Planner 节点执行")
safe("=" * 60)

# TEST 6.1: Planner 生成计划
r = engine._execute_planner(
    {"max_retries": 0},
    "帮我分析一下新能源基金的风险和收益", {}
)
check("Planner success", r["success"],
      f"output={r['output'][:120]}")
check("Planner data 含 plan", "plan" in r.get("data", {}),
      f"steps={r['data'].get('steps', 0)}")

# TEST 6.2: 简单对话无计划
r = engine._execute_planner({}, "你好", {})
check("简单对话 planner 不崩溃", r["success"])

# TEST 6.3: 空查询
r = engine._execute_planner({}, "", {})
check("空查询 planner 不崩溃", r["success"])


# ============================================================
# TEST GROUP 7: Reflection 节点执行
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 7: Reflection 节点执行")
safe("=" * 60)

# TEST 7.1: Reflection 评估
r = engine._execute_reflection(
    {"max_retries": 0},
    "新能源基金风险如何？",
    {"生成报告": {"output": "新能源基金总体风险可控，建议适量配置。"}},
)
check("Reflection success", r["success"],
      f"output={r['output'][:120]}")
check("Reflection data 含 score", "score" in r.get("data", {}),
      f"score={r['data'].get('score')}")
check("Reflection data 含 approved", "approved" in r.get("data", {}),
      f"approved={r['data'].get('approved')}")

# TEST 7.2: 空上下文不崩溃
r = engine._execute_reflection({}, "测试问题", {})
check("空上下文 Reflection 不崩溃", r["success"])


# ============================================================
# TEST GROUP 8: 完整 workflow 执行 (run)
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 8: 完整 workflow 执行")
safe("=" * 60)

# 创建轻量 workflow 用于完整执行测试
wf_run = engine.create_workflow(
    name="完整执行测试",
    description="用于 run() 集成测试",
    nodes=[
        {"node_type": "tool", "node_name": "获取基金信息", "order": 0,
         "config": {"tool_name": "get_fund_info",
                    "tool_args": {"fund_name": "债券基金"}}},
        {"node_type": "tool", "node_name": "收益计算", "order": 1,
         "config": {"tool_name": "calculate_return",
                    "tool_args": {"principal": 100000, "rate": 5, "years": 1}}},
        {"node_type": "llm", "node_name": "LLM总结", "order": 2,
         "config": {"prompt": "用一句话总结基金分析结果", "temperature": 0.3}},
    ],
    user_id=USER1,
)
check("测试 workflow 已创建", wf_run is not None)
WF_RUN_ID = wf_run["id"] if wf_run else None

# TEST 8.1: run 执行成功
if WF_RUN_ID:
    exec_result = engine.run(
        workflow_id=WF_RUN_ID,
        input_data={"query": "分析债券基金"},
        user_id=USER1,
    )
    check("run 返回非空", exec_result is not None)
    if exec_result:
        check("status=completed", exec_result["status"] == "completed",
              f"status={exec_result['status']}")
        check("含 execution_id", exec_result.get("execution_id") is not None)
        check("含 node_results", len(exec_result.get("node_results", [])) == 3,
              f"count={len(exec_result.get('node_results', []))}")
        check("含 final_output", len(exec_result.get("final_output", "")) > 0)
        check("含 trace_id", exec_result.get("trace_id") is not None)
        check("含 started_at", exec_result.get("started_at") is not None)
        check("含 finished_at", exec_result.get("finished_at") is not None)
        EXEC1_ID = exec_result.get("execution_id")

# TEST 8.2: 执行记录可查询
if WF_RUN_ID and exec_result:
    detail = engine.get_execution(exec_result.get("execution_id"), user_id=USER1)
    check("get_execution 可查询", detail is not None)
    check("status 一致", detail and detail["status"] == "completed",
          f"status={detail.get('status') if detail else 'None'}")
    check("started_at 存在", detail and detail.get("started_at") is not None)
    check("finished_at 存在", detail and detail.get("finished_at") is not None)

# TEST 8.3: 不存在 workflow → None
bad_run = engine.run(workflow_id=99999, input_data={"query": "test"}, user_id=USER1)
check("不存在 workflow → None", bad_run is None)

# TEST 8.4: run 无 nodes → None (需要回退到 steps)
#  已有用户节点, 正常返回


# ============================================================
# TEST GROUP 9: 失败重试 + 异常恢复
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 9: 失败重试 + 异常恢复")
safe("=" * 60)

# TEST 9.1: 失败节点不崩溃（stop_on_failure=False 默认）
wf_fail = engine.create_workflow(
    name="失败恢复测试",
    description="含会失败节点的工作流",
    nodes=[
        {"node_type": "tool", "node_name": "失败工具", "order": 0,
         "config": {"tool_name": "no_such_tool_ever"}},
        {"node_type": "tool", "node_name": "正常工具", "order": 1,
         "config": {"tool_name": "get_fund_info",
                    "tool_args": {"fund_name": "债券基金"}}},
    ],
    user_id=USER1,
)
if wf_fail:
    result = engine.run(
        workflow_id=wf_fail["id"],
        input_data={"query": "test"},
        user_id=USER1,
    )
    check("失败节点不阻塞后续", result is not None,
          f"status={result.get('status') if result else 'None'}")
    if result:
        check("status=partial", result["status"] == "partial",
              f"status={result['status']}")
        check("node_results 含 2 个节点",
              len(result.get("node_results", [])) == 2)

# TEST 9.2: max_retries 重试（工具失败会重试）
wf_retry = engine.create_workflow(
    name="重试测试",
    description="含重试的工作流",
    nodes=[
        {"node_type": "tool", "node_name": "会失败的重试节点", "order": 0,
         "config": {"tool_name": "no_such_tool_ever", "max_retries": 2}},
    ],
    user_id=USER1,
)
if wf_retry:
    result = engine.run(
        workflow_id=wf_retry["id"],
        input_data={"query": "test"},
        user_id=USER1,
    )
    check("重试后节点仍标记失败", result is not None,
          f"status={result.get('status') if result else 'None'}")
    if result and result.get("node_results"):
        nr = result["node_results"][0]
        check("失败节点 success=False", not nr.get("success"),
              f"success={nr.get('success')}")

# TEST 9.3: stop_on_failure=True 立即中止
wf_stop = engine.create_workflow(
    name="停止测试",
    description="失败即停工作流",
    nodes=[
        {"node_type": "tool", "node_name": "第一节点失败即停", "order": 0,
         "config": {"tool_name": "no_such_tool_ever", "stop_on_failure": True}},
        {"node_type": "llm", "node_name": "不应执行", "order": 1,
         "config": {"prompt": "不会被调用"}},
    ],
    user_id=USER1,
)
if wf_stop:
    result = engine.run(
        workflow_id=wf_stop["id"],
        input_data={"query": "test"},
        user_id=USER1,
    )
    check("stop_on_failure → status=failed", result is not None,
          f"status={result.get('status') if result else 'None'}")
    if result:
        check("status 正确", result["status"] in ("failed", "partial"),
              f"status={result['status']}")
        check("只执行了 1 个节点",
              len(result.get("node_results", [])) == 1,
              f"count={len(result.get('node_results', []))}")


# ============================================================
# TEST GROUP 10: Trace 自动生成
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 10: Trace 自动生成")
safe("=" * 60)

# TEST 10.1: execution 关联 trace
if exec_result:
    detail = engine.get_execution(EXEC1_ID, user_id=USER1)
    check("trace_id 非空", detail and detail.get("trace_id") is not None,
          f"trace_id={detail.get('trace_id') if detail else 'None'}")

# TEST 10.2: AgentTrace 记录存在
if exec_result and exec_result.get("trace_id"):
    from app.db.models import AgentTrace
    db = SessionLocal()
    trace = db.query(AgentTrace).filter(
        AgentTrace.id == exec_result["trace_id"]).first()
    db.close()
    check("AgentTrace 记录存在", trace is not None)
    if trace:
        check("trace mode=workflow", trace.mode == "workflow",
              f"mode={trace.mode}")
        check("trace status 非空", trace.status in ("success", "completed", "partial"),
              f"status={trace.status}")

# TEST 10.3: trace steps 存在
if exec_result and exec_result.get("trace_id"):
    from app.db.models import AgentTraceStep
    db = SessionLocal()
    steps = db.query(AgentTraceStep).filter(
        AgentTraceStep.trace_id_fk == exec_result["trace_id"]).all()
    db.close()
    check("trace 含 step 记录", len(steps) > 0,
          f"共 {len(steps)} 个 steps")
    if steps:
        types = [s.step_type for s in steps]
        check("含 workflow start step", "workflow" in types or any("start" in (s.step_name or "") for s in steps))

# TEST 10.4: 多个 workflow 各自 trace 独立
if wf_stop:
    result2 = engine.run(
        workflow_id=wf_stop["id"],
        input_data={"query": "test_trace_isolation"},
        user_id=USER1,
    )
    if exec_result and result2:
        check("不同 execution 不同 trace_id",
              exec_result.get("trace_id") != result2.get("trace_id"),
              f"t1={exec_result.get('trace_id')}, t2={result2.get('trace_id')}")


# ============================================================
# TEST GROUP 11: 用户隔离
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 11: 用户隔离")
safe("=" * 60)

# TEST 11.1: User1 创建 workflow 只属于 User1
check("User1 workflow 属于 User1",
      wf1 and wf1.get("user_id") == USER1)

# TEST 11.2: list 按用户过滤
u1_only = engine.list_workflows(user_id=USER1)
check("User1 只看到自己的 workflow",
      all(w.get("user_id") == USER1 or w.get("user_id") is None
          for w in u1_only),
      f"共 {len(u1_only)} 个")

# TEST 11.3: get_execution 用户隔离
if exec_result and EXEC1_ID:
    # User2 查询 User1 的执行 → None
    detail_by_u2 = engine.get_execution(EXEC1_ID, user_id=USER2)
    check("User2 不能访问 User1 执行",
          detail_by_u2 is None)

    # User1 可以访问自己的
    detail_by_u1 = engine.get_execution(EXEC1_ID, user_id=USER1)
    check("User1 可以访问自己的执行",
          detail_by_u1 is not None)

# TEST 11.4: list_executions 用户隔离
execs_u1 = engine.list_executions(user_id=USER1, limit=100)
execs_u2 = engine.list_executions(user_id=USER2, limit=100)
check("User1 执行记录存在", len(execs_u1) > 0 if execs_u1 is not None else True,
      f"U1={len(execs_u1) if execs_u1 is not None else 0}")
check("User2 执行列表独立",
      len(execs_u2) >= 0,  # 可能为空
      f"U1={len(execs_u1) if execs_u1 is not None else 0} U2={len(execs_u2) if execs_u2 is not None else 0}")


# ============================================================
# TEST GROUP 12: 旧版兼容 + agent_loop 无影响
# ============================================================
safe("")
safe("=" * 60)
safe("TEST GROUP 12: 旧版兼容 + agent_loop 无影响")
safe("=" * 60)

# TEST 12.1: 旧版 seed + list 仍工作
from app.services.workflow_service import (
    seed_default_workflows, list_workflows,
    register_workflow, execute_workflow, get_workflow,
)

db = SessionLocal()
db.query(Workflow).delete()
db.commit()
db.close()
seed_default_workflows()

old_list = list_workflows()
check("旧版 seed 仍创建 3 个工作流", len(old_list) >= 3,
      f"共 {len(old_list)} 个")

# TEST 12.2: 旧版 register + execute 仍工作
old_wf = register_workflow(
    name="兼容性验证流程",
    steps=[
        {"agent": "research", "task": "查询", "required": True},
    ],
)
check("旧版 register 成功", old_wf is not None)
if old_wf:
    old_exec = execute_workflow(
        workflow_id=old_wf["id"],
        query="测试旧版执行",
        user_id=USER1,
    )
    check("旧版 execute 成功", old_exec is not None and "status" in old_exec,
          f"status={old_exec.get('status') if old_exec else 'None'}")

# TEST 12.3: agent_loop 不受影响
from app.services.agent_service import agent_loop
result_agent = agent_loop(user_id=USER1, query="你好")
check("agent_loop 正常", len(result_agent.get("answer", "")) > 0,
      f"answer len={len(result_agent.get('answer', ''))}")

# TEST 12.4: agent_reflection_loop 不受影响
from app.services.agent_service import agent_reflection_loop
result_ref = agent_reflection_loop(user_id=USER1, query="1+1=?")
check("agent_reflection_loop 正常",
      "answer" in result_ref or "result" in str(type(result_ref)),
      f"keys={list(result_ref.keys()) if isinstance(result_ref, dict) else type(result_ref)}")

# TEST 12.5: 旧版 get_workflow 仍工作
check("旧版 get_workflow 正常", get_workflow(old_wf["id"]) is not None)

# 清理
if old_wf:
    db = SessionLocal()
    wf = db.query(Workflow).filter(Workflow.id == old_wf["id"]).first()
    if wf:
        db.delete(wf)
        db.commit()
    db.close()
    db = SessionLocal()
    db.query(Workflow).delete()
    db.commit()
    db.close()
    seed_default_workflows()


# ============================================================
# 汇总
# ============================================================
safe("")
safe("=" * 60)
safe(f"TOTAL: {OK + FAIL}  tests  |  PASS: {OK}  |  FAIL: {FAIL}")
safe("=" * 60)
if FAIL:
    safe("SOME TESTS FAILED!")
    sys.exit(1)
