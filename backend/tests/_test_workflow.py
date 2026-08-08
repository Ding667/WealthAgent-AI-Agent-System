# -*- coding: utf-8 -*-
"""Phase 10-12: Agent Workflow Engine 测试"""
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
# TEST GROUP 1: 默认工作流播种
# ============================================================
safe("=" * 60)
safe("TEST GROUP 1: 默认工作流播种")
safe("=" * 60)

from app.db.database import SessionLocal, engine
from app.db.models import Workflow, Base
from app.services.workflow_service import (
    seed_default_workflows,
    register_workflow,
    list_workflows,
    get_workflow,
    execute_workflow,
    register_agent,
    _agent_registry,
)

# 确保表存在
Base.metadata.create_all(bind=engine)

# 清理
db = SessionLocal()
db.query(Workflow).delete()
db.commit()
db.close()

# 播种
seed_default_workflows()

# TEST 1.1: 默认工作流数量
db = SessionLocal()
wfs = db.query(Workflow).all()
check("默认工作流 = 3 个", len(wfs) == 3,
      f"共 {len(wfs)} 个: {[w.name for w in wfs]}")
db.close()

# TEST 1.2: 包含"基金分析流程"
db = SessionLocal()
fund_wf = db.query(Workflow).filter(Workflow.name == "基金分析流程").first()
check("存在「基金分析流程」", fund_wf is not None and fund_wf.enabled,
      f"enabled={fund_wf.enabled if fund_wf else 'None'}")
if fund_wf:
    check("基金分析流程 4 步", len(fund_wf.steps) == 4,
          f"steps={len(fund_wf.steps)}: {[s['agent'] for s in fund_wf.steps]}")
    check("第1步是 research", fund_wf.steps[0]["agent"] == "research",
          f"agent={fund_wf.steps[0]['agent']}")
    check("第4步是 compliance(optional)", fund_wf.steps[3]["agent"] == "compliance" and not fund_wf.steps[3].get("required", True),
          f"agent={fund_wf.steps[3]['agent']}, required={fund_wf.steps[3].get('required')}")
db.close()

# TEST 1.3: 幂等性
seed_default_workflows()
db = SessionLocal()
count2 = db.query(Workflow).count()
db.close()
check("二次播种 count 不变", count2 == 3)


# ============================================================
# TEST GROUP 2: 工作流 CRUD
# ============================================================
safe("=" * 60)
safe("TEST GROUP 2: 工作流 CRUD")
safe("=" * 60)

# TEST 2.1: register_workflow 创建自定义工作流
r = register_workflow(
    name="测试流程",
    steps=[
        {"agent": "research", "task": "查询数据", "required": True},
        {"agent": "advisor", "task": "生成建议", "required": False},
    ],
    description="用于测试的自定义流程",
    enabled=True,
)
check("注册自定义工作流", r is not None and r["name"] == "测试流程",
      f"id={r['id'] if r else 'None'}, steps_count={len(r['steps']) if r else 0}")

# TEST 2.2: 重复名称返回 None
r2 = register_workflow(name="测试流程", steps=[{"agent": "risk", "task": "测试"}])
check("重复名称 → None", r2 is None, f"result={r2}")

# TEST 2.3: list_workflows 含新工作流
all_wf = list_workflows()
check("list_workflows 含 4 个工作流", len(all_wf) == 4,
      f"共 {len(all_wf)}: {[w['name'] for w in all_wf]}")

# TEST 2.4: enabled_only 过滤
enabled_only = list_workflows(enabled_only=True)
check("enabled_only=True 过滤", len(enabled_only) == 4,
      f"共 {len(enabled_only)}")

# TEST 2.5: get_workflow 获取详情
if r:
    detail = get_workflow(r["id"])
    check("get_workflow 返回完整信息",
          detail is not None and "steps" in detail and "name" in detail,
          f"keys={list(detail.keys()) if detail else 'None'}")


# ============================================================
# TEST GROUP 3: Agent 注册表
# ============================================================
safe("=" * 60)
safe("TEST GROUP 3: Agent Registry")
safe("=" * 60)

# TEST 3.1: 内置 agent 已注册
for name in ["research", "risk", "advisor", "compliance"]:
    check(f"agent '{name}' 已注册", name in _agent_registry,
          f"registered={name in _agent_registry}")

# TEST 3.2: 注册自定义 agent
def _mock_agent(query, context=None):
    return {
        "agent": "mock",
        "output": f"Mock: {query[:30]}",
        "data": {"mock_data": True},
        "usage": {"total_tokens": 10},
        "duration_ms": 5,
        "success": True,
    }

register_agent("mock", _mock_agent)
check("mock agent 已注册", "mock" in _agent_registry)

# TEST 3.3: mock agent 可执行
result = _agent_registry["mock"]("hello", None)
check("mock agent 返回正确结构",
      result["success"] and result["agent"] == "mock" and "output" in result,
      f"output={result.get('output', '')[:40]}")


# ============================================================
# TEST GROUP 4: execute_workflow（Mock Agent 测试）
# ============================================================
safe("=" * 60)
safe("TEST GROUP 4: execute_workflow 结构验证")
safe("=" * 60)

# 用 mock agent 注册一个测试工作流
mock_wf = register_workflow(
    name="Mock测试流程",
    steps=[
        {"agent": "mock", "task": "步骤1", "required": True},
        {"agent": "mock", "task": "步骤2", "required": True},
    ],
    description="全 mock agent 测试",
)
check("Mock 工作流已创建", mock_wf is not None)

# TEST 4.1: 执行 Mock 工作流
if mock_wf:
    exec_result = execute_workflow(
        workflow_id=mock_wf["id"],
        query="测试问题",
        user_id=1,
    )
    check("execute_workflow 返回非空", exec_result is not None)

    if exec_result:
        check("status = completed", exec_result["status"] == "completed",
              f"status={exec_result['status']}")
        check("completed_steps = 2", exec_result["completed_steps"] == 2)
        check("failed_steps = 0", exec_result["failed_steps"] == 0)
        check("total_steps = 2", exec_result["total_steps"] == 2)
        check("含 workflow_name", "workflow_name" in exec_result,
              f"name={exec_result.get('workflow_name')}")
        check("含 final_output", "final_output" in exec_result and len(exec_result["final_output"]) > 0)
        check("含 steps 数组", "steps" in exec_result and len(exec_result["steps"]) == 2)
        check("含 total_duration_ms", "total_duration_ms" in exec_result)
        check("含 total_tokens", "total_tokens" in exec_result)

        # 检查步骤详情
        for i, step in enumerate(exec_result["steps"]):
            for field in ["agent", "task", "status", "output", "duration_ms"]:
                check(f"step[{i}] 含 {field}", field in step,
                      f"value={step.get(field)}")


# ============================================================
# TEST GROUP 5: 失败恢复（required vs non-required）
# ============================================================
safe("=" * 60)
safe("TEST GROUP 5: 失败恢复")
safe("=" * 60)

# 注册一个会失败的 agent
def _failing_agent(query, context=None):
    raise RuntimeError("模拟 Agent 执行失败")

register_agent("failer", _failing_agent)

# TEST 5.1: required 步骤失败，流程 partial
wf_fail_required = register_workflow(
    name="失败测试-required",
    steps=[
        {"agent": "failer", "task": "会失败", "required": True},
        {"agent": "mock", "task": "不应该执行", "required": True},
    ],
)
if wf_fail_required:
    result = execute_workflow(workflow_id=wf_fail_required["id"], query="test")
    check("required 失败 → status != completed",
          result is not None and result["status"] != "completed",
          f"status={result['status'] if result else 'None'}")
    check("required 失败 → completed_steps < total_steps",
          result is not None and result["completed_steps"] < result["total_steps"],
          f"completed={result['completed_steps']}/{result['total_steps']}")

# TEST 5.2: non-required 步骤失败，流程继续
wf_fail_optional = register_workflow(
    name="失败测试-optional",
    steps=[
        {"agent": "failer", "task": "会失败但不阻断", "required": False},
        {"agent": "mock", "task": "应该继续执行", "required": True},
    ],
)
if wf_fail_optional:
    result2 = execute_workflow(workflow_id=wf_fail_optional["id"], query="test")
    check("non-required 失败 → 后续继续执行",
          result2 is not None and result2["completed_steps"] >= 1,
          f"completed={result2['completed_steps']}/{result2['total_steps']}")

# TEST 5.3: stop_on_failure=True
if wf_fail_required:
    wf_stop = register_workflow(
        name="失败测试-stop",
        steps=[
            {"agent": "failer", "task": "会失败", "required": True},
            {"agent": "mock", "task": "不应执行", "required": True},
        ],
    )
    if wf_stop:
        result3 = execute_workflow(
            workflow_id=wf_stop["id"],
            query="test",
            stop_on_failure=True,
        )
        check("stop_on_failure=True → status=failed",
              result3 is not None and result3["status"] == "failed",
              f"status={result3['status'] if result3 else 'None'}")


# ============================================================
# TEST GROUP 6: 步骤追踪详情
# ============================================================
safe("=" * 60)
safe("TEST GROUP 6: 步骤追踪")
safe("=" * 60)

# TEST 6.1: 每步包含完整追踪信息
if exec_result and "steps" in exec_result:
    step0 = exec_result["steps"][0]
    check("step index=1", step0.get("index") == 1, f"index={step0.get('index')}")
    check("step agent=mock", step0.get("agent") == "mock")
    check("step task 非空", step0.get("task") and len(step0["task"]) > 0)
    check("step status=completed", step0.get("status") == "completed")
    check("step output 非空", step0.get("output") and len(step0["output"]) > 0)
    check("step duration_ms >= 0", step0.get("duration_ms", -1) >= 0)
    check("step required 标记", "required" in step0)

# TEST 6.2: 失败步骤含 error 字段
if wf_fail_required:
    fail_result = execute_workflow(workflow_id=wf_fail_required["id"], query="test")
    if fail_result and fail_result["steps"]:
        failed_step = fail_result["steps"][0]
        check("失败步骤含 error", failed_step.get("error") is not None,
              f"error={failed_step.get('error', '')[:60]}")
        check("失败步骤 status=failed", failed_step["status"] == "failed")


# ============================================================
# TEST GROUP 7: API 数据结构验证
# ============================================================
safe("=" * 60)
safe("TEST GROUP 7: API 数据格式")
safe("=" * 60)

# TEST 7.1: list_workflows 返回正确格式
wfs_list = list_workflows()
check("list_workflows 返回 list", isinstance(wfs_list, list))
if wfs_list:
    w0 = wfs_list[0]
    for key in ["id", "name", "description", "steps_count", "steps", "enabled", "created_at"]:
        check(f"workflow dict 含 {key}", key in w0,
              f"value={w0.get(key)}")
    check("steps 是 list", isinstance(w0["steps"], list))

# TEST 7.2: execute_workflow 报告包含关键字段
report_keys = [
    "workflow_id", "workflow_name", "query",
    "total_steps", "completed_steps", "failed_steps",
    "status", "final_output", "steps",
    "total_duration_ms", "total_tokens",
]
if exec_result:
    for key in report_keys:
        check(f"report 含 {key}", key in exec_result,
              f"value={exec_result.get(key)}")

# TEST 7.3: 状态值合法
valid_statuses = {"completed", "partial", "failed"}
if exec_result:
    check("status 合法", exec_result["status"] in valid_statuses,
          f"status={exec_result['status']}")


# ============================================================
# TEST GROUP 8: 默认 workflow steps 结构
# ============================================================
safe("=" * 60)
safe("TEST GROUP 8: 默认步骤结构")
safe("=" * 60)

db = SessionLocal()
fund_wf = db.query(Workflow).filter(Workflow.name == "基金分析流程").first()
db.close()

if fund_wf:
    for i, step in enumerate(fund_wf.steps):
        check(f"基金分析流程 step[{i}] 含 agent", "agent" in step)
        check(f"基金分析流程 step[{i}] 含 task", "task" in step)
        check(f"基金分析流程 step[{i}] agent 合法",
              step["agent"] in _agent_registry,
              f"agent={step['agent']}")


# ============================================================
# 汇总
# ============================================================
safe("")
safe(f"TOTAL: {OK + FAIL}  tests  |  PASS: {OK}  |  FAIL: {FAIL}")
if FAIL:
    safe("SOME TESTS FAILED!")
    sys.exit(1)
