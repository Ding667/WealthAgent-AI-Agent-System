# -*- coding: utf-8 -*-
"""Phase 10-9: Prompt Management 提示词管理系统 测试"""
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
# TEST GROUP 1: Prompt 创建与版本递增
# ============================================================
safe("=" * 60)
safe("TEST GROUP 1: Prompt 创建与版本递增")
safe("=" * 60)

from app.db.database import SessionLocal, engine
from app.db.models import PromptTemplate, Base
from app.services.prompt_service import (
    seed_defaults,
    create_prompt,
    update_prompt,
    list_prompts,
    get_prompt_detail,
    get_active_prompt,
    rollback_prompt,
)

# 确保表存在
Base.metadata.create_all(bind=engine)

# 清理测试数据
db = SessionLocal()
db.query(PromptTemplate).delete()
db.commit()
db.close()

# 初始化默认 prompt
seed_defaults()

# TEST 1.1: 默认 prompt 已播种
db = SessionLocal()
prompts = db.query(PromptTemplate).all()
check("默认 prompt 已播种 >= 6 个", len(prompts) >= 6,
      f"共 {len(prompts)} 个: {[p.name for p in prompts]}")
db.close()

# TEST 1.2: planner prompt 存在且激活
db = SessionLocal()
planner = db.query(PromptTemplate).filter(
    PromptTemplate.name == "planner", PromptTemplate.enabled == True
).first()
check("planner prompt 激活中(system_prompt)", planner is not None and planner.version == 1,
      f"version={planner.version if planner else 'None'}, desc={planner.description if planner else 'None'}")
db.close()

# TEST 1.3: 创建新版本 —— 版本号递增
r1 = create_prompt("planner", "你是更好的规划器 v2", "升级为v2", activate=False)
check("创建 planner v2(不激活)", r1 is not None and r1["version"] == 2,
      f"version={r1['version'] if r1 else 'None'}, enabled={r1['enabled'] if r1 else 'None'}")

# TEST 1.4: 当前激活版本仍是 v1
active_text = get_active_prompt("planner")
check("激活版本仍是 v1", active_text is not None and "v2" not in active_text,
      f"active_text first 60 chars: {active_text[:60] if active_text else 'None'}")

# TEST 1.5: 创建并激活新版本 —— 版本号递增为3
r2 = create_prompt("planner", "你是更好的规划器 v3", "升级为v3", activate=True)
check("创建 planner v3(激活)", r2 is not None and r2["version"] == 3 and r2["enabled"] == True,
      f"version={r2['version'] if r2 else 'None'}, enabled={r2['enabled'] if r2 else 'None'}")

# TEST 1.6: 激活版本现在是 v3
active_text2 = get_active_prompt("planner")
check("激活版本切换到 v3", active_text2 is not None and "v3" in active_text2,
      f"active_text: {active_text2[:80] if active_text2 else 'None'}")


# ============================================================
# TEST GROUP 2: 版本回滚
# ============================================================
safe("=" * 60)
safe("TEST GROUP 2: 版本回滚")
safe("=" * 60)

# TEST 2.1: 回滚到 v1
r_rollback = rollback_prompt("planner", 1)
check("回滚 planner → v1", r_rollback is not None and r_rollback["version"] == 1,
      f"result={r_rollback}")

# TEST 2.2: 激活版本变为 v1
active_v1 = get_active_prompt("planner")
check("回滚后激活版本 = v1", active_v1 is not None and "v2" not in active_v1 and "v3" not in active_v1,
      f"active_text first 60 chars: {active_v1[:60] if active_v1 else 'None'}")

# TEST 2.3: v1 的 enabled=True
db = SessionLocal()
v1 = db.query(PromptTemplate).filter(
    PromptTemplate.name == "planner", PromptTemplate.version == 1
).first()
check("DB中 v1 enabled=True", v1 is not None and v1.enabled == True,
      f"v1.enabled={v1.enabled if v1 else 'None'}")
db.close()

# TEST 2.4: v2, v3 的 enabled=False
db = SessionLocal()
for v in [2, 3]:
    p = db.query(PromptTemplate).filter(
        PromptTemplate.name == "planner", PromptTemplate.version == v
    ).first()
    check(f"DB中 v{v} enabled=False", p is not None and p.enabled == False,
          f"v{v}.enabled={p.enabled if p else 'None'}")
db.close()

# TEST 2.5: 回滚到不存在的版本返回 None
r_none = rollback_prompt("planner", 999)
check("回滚不存在版本返回 None", r_none is None, f"result={r_none}")


# ============================================================
# TEST GROUP 3: update_prompt
# ============================================================
safe("=" * 60)
safe("TEST GROUP 3: update_prompt（不改变版本号）")
safe("=" * 60)

# TEST 3.1: 更新内容（不改变版本号）
prompt_id = v1.id if 'v1' in dir() else None
if prompt_id is None:
    db = SessionLocal()
    v1_obj = db.query(PromptTemplate).filter(PromptTemplate.name == "planner", PromptTemplate.version == 1).first()
    prompt_id = v1_obj.id if v1_obj else None
    db.close()

r_update = update_prompt(prompt_id, "你是更好的规划器 v1.1", "小修改")
check("更新 prompt 内容", r_update is not None and r_update["version"] == 1,
      f"version={r_update['version'] if r_update else 'None'}, desc={r_update['description'] if r_update else 'None'}")

# TEST 3.2: 只更新描述
r_update2 = update_prompt(prompt_id, description="再次修改描述")
check("只更新描述", r_update2 is not None and r_update2["description"] == "再次修改描述",
      f"desc={r_update2['description'] if r_update2 else 'None'}")


# ============================================================
# TEST GROUP 4: list_prompts / get_prompt_detail
# ============================================================
safe("=" * 60)
safe("TEST GROUP 4: list_prompts / get_prompt_detail")
safe("=" * 60)

# TEST 4.1: list_prompts 全部
all_prompts = list_prompts()
check("list_prompts 全部返回列表", all_prompts is not None and len(all_prompts) >= 6,
      f"共 {len(all_prompts) if all_prompts else 0} 个")

# TEST 4.2: list_prompts 按 name 过滤
planner_list = list_prompts(name="planner")
check("list_prompts(planner) = 3 个版本", planner_list is not None and len(planner_list) == 3,
      f"共 {len(planner_list) if planner_list else 0} 个: {[p['version'] for p in planner_list] if planner_list else 'None'}")

# TEST 4.3: system_prompt 摘要仅 80 字符
if planner_list:
    p0 = planner_list[0]
    check("system_prompt_preview ≤ 83 字符",
          len(p0.get("system_prompt_preview", "")) <= 83,
          f"length={len(p0.get('system_prompt_preview', ''))}")

# TEST 4.4: get_prompt_detail 含全文
if prompt_id:
    detail = get_prompt_detail(prompt_id)
    check("get_prompt_detail 含完整文本", detail is not None and len(detail["system_prompt"]) > 10,
          f"system_prompt length={len(detail['system_prompt']) if detail else 0}")

# TEST 4.5: 不存在的 id 返回 None
detail_none = get_prompt_detail(99999)
check("不存在的 id 返回 None", detail_none is None, f"result={detail_none}")


# ============================================================
# TEST GROUP 5: Agent 读取最新 Prompt（核心功能验证）
# ============================================================
safe("=" * 60)
safe("TEST GROUP 5: Agent 读取最新 Prompt")
safe("=" * 60)

from app.services.prompt_service import DEFAULT_PROMPTS

# 先恢复 planner 到原始 v1
rollback_prompt("planner", 1)
# 更新回原始内容
db = SessionLocal()
p1 = db.query(PromptTemplate).filter(PromptTemplate.name == "planner", PromptTemplate.version == 1).first()
if p1:
    p1.system_prompt = DEFAULT_PROMPTS["planner"]["system_prompt"]
    p1.description = "初始版本：任务规划 prompt"
    db.commit()
db.close()

# TEST 5.1: get_active_prompt 返回 planner prompt
original_text = get_active_prompt("planner")
check("get_active_prompt(planner) 非空", original_text is not None and len(original_text) > 100,
      f"length={len(original_text) if original_text else 0}")

# TEST 5.2: 创建并激活新版本，Agent 应立即读取到新版本
r_new = create_prompt("planner", "你是新版本规划器 PRO", "新版测试", activate=True)
check("创建新版本规划器 PRO", r_new is not None and r_new["enabled"] == True,
      f"result={r_new}")

new_text = get_active_prompt("planner")
check("Agent 读取到新版 prompt", new_text is not None and "PRO" in new_text,
      f"text: {new_text[:60] if new_text else 'None'}")

# TEST 5.3: rollback 后 Agent 读取到旧版
rollback_prompt("planner", 1)
rolled_text = get_active_prompt("planner")
check("回滚后 Agent 读取到旧版", rolled_text is not None and "PRO" not in rolled_text and "任务规划器" in rolled_text,
      f"text first 30 chars: {rolled_text[:30] if rolled_text else 'None'}")

# TEST 5.4: agent_tool prompt 也可动态读取
agent_tool_text = get_active_prompt("agent_tool")
check("get_active_prompt(agent_tool) 非空", agent_tool_text is not None and "财富管理助手" in agent_tool_text,
      f"length={len(agent_tool_text) if agent_tool_text else 0}")

# TEST 5.5: reflection prompt 动态读取
reflection_text = get_active_prompt("reflection")
check("get_active_prompt(reflection) 非空", reflection_text is not None and "审核专家" in reflection_text,
      f"length={len(reflection_text) if reflection_text else 0}")

# TEST 5.6: evaluation prompt 动态读取
eval_text = get_active_prompt("evaluation")
check("get_active_prompt(evaluation) 非空", eval_text is not None and "评测专家" in eval_text,
      f"length={len(eval_text) if eval_text else 0}")

# TEST 5.7: 不存在的 name 返回 None（无需播种）
fake = get_active_prompt("nonexistent_prompt_xyz")
check("不存在的 name → 返回 None", fake is None,
      f"result = {fake}")

# TEST 5.8: agent_synthesis 和 agent_correction prompt 非空
for name in ["agent_synthesis", "agent_correction"]:
    text = get_active_prompt(name)
    check(f"get_active_prompt({name}) 非空", text is not None and len(text) > 50,
          f"length={len(text) if text else 0}")


# ============================================================
# TEST GROUP 6: API 端点测试（通过 service 层模拟）
# ============================================================
safe("=" * 60)
safe("TEST GROUP 6: API service 层端点验证")
safe("=" * 60)

# 清理并重新播种
db = SessionLocal()
db.query(PromptTemplate).delete()
db.commit()
db.close()
seed_defaults()

# TEST 6.1: POST /api/prompts → create_prompt
# 模拟: 创建一个新版本的 prompt
r_create = create_prompt("evaluation", "新评测标准：v2 版本", "评测升级", activate=True)
check("POST /prompts: 创建 evaluation v2", r_create is not None and r_create["version"] == 2,
      f"result={r_create}")

# TEST 6.2: GET /api/prompts → list_prompts
all_list = list_prompts(name="evaluation")
check("GET /prompts: 列出 evaluation(含v1,v2)",
      all_list is not None and len([p for p in all_list if p["name"] == "evaluation"]) == 2,
      f"count={len(all_list) if all_list else 0}")

# TEST 6.3: PUT /api/prompts/{id} → update_prompt
eval_list = [p for p in all_list if p["name"] == "evaluation" and p["version"] == 2]
if eval_list:
    eval_id = eval_list[0]["id"]
    r_put = update_prompt(eval_id, description="更新描述")
    check(f"PUT /prompts/{eval_id}: 更新描述", r_put is not None and r_put["description"] == "更新描述",
          f"desc={r_put['description'] if r_put else 'None'}")

# TEST 6.4: POST /prompts/{id}/activate → rollback
eval_v1 = [p for p in all_list if p["name"] == "evaluation" and p["version"] == 1]
if eval_v1:
    r_activate = rollback_prompt("evaluation", eval_v1[0]["version"])
    check(f"POST /prompts/eval/activate: 激活 v1",
          r_activate is not None and r_activate["enabled"] == True,
          f"result={r_activate}")

# TEST 6.5: GET /prompts/active/{name} → get_active_prompt
active_eval = get_active_prompt("evaluation")
check("GET /prompts/active/evaluation: 返回激活 prompt",
      active_eval is not None and "质量评测专家" in active_eval,
      f"text first 30 chars: {active_eval[:30] if active_eval else 'None'}")

# TEST 6.6: GET /prompts/{id} → get_prompt_detail
if eval_v1:
    detail = get_prompt_detail(eval_v1[0]["id"])
    check(f"GET /prompts/{eval_v1[0]['id']}: 获取完整 prompt",
          detail is not None and "system_prompt" in detail,
          f"keys={list(detail.keys()) if detail else 'None'}")


# ============================================================
# TEST GROUP 7: 并发安全 —— 同一 name 只有一个 enabled
# ============================================================
safe("=" * 60)
safe("TEST GROUP 7: 并发安全")
safe("=" * 60)

# TEST 7.1: 创建多个版本后，始终只有一个 enabled
db = SessionLocal()
for name in ["reflection"]:
    enabled_count = db.query(PromptTemplate).filter(
        PromptTemplate.name == name, PromptTemplate.enabled == True
    ).count()
    check(f"{name}: 仅 1 个 enabled", enabled_count == 1,
          f"enabled_count={enabled_count}")
db.close()

# TEST 7.2: 重新激活后，旧 enabled 被清掉
r_re_activate = create_prompt("reflection", "新版反思", "重激活测试", activate=True)
db = SessionLocal()
reflection_enabled = db.query(PromptTemplate).filter(
    PromptTemplate.name == "reflection", PromptTemplate.enabled == True
).count()
check("重新激活后仅 1 个 enabled(2)", reflection_enabled == 1,
      f"enabled_count={reflection_enabled}")
db.close()


# ============================================================
# 汇总
# ============================================================
safe("")
safe(f"TOTAL: {OK + FAIL}  tests  |  PASS: {OK}  |  FAIL: {FAIL}")
if FAIL:
    safe("SOME TESTS FAILED!")
    sys.exit(1)
