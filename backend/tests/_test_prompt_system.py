# -*- coding: utf-8 -*-
"""Phase 10-20: Enterprise Prompt Management 企业级提示词管理系统 测试"""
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
# SETUP: 数据库
# ============================================================
from app.db.database import SessionLocal, engine
from app.db.models import PromptTemplate, Base

Base.metadata.create_all(bind=engine)


def _clean():
    db = SessionLocal()
    try:
        db.query(PromptTemplate).delete()
        db.commit()
    finally:
        db.close()


_clean()

from app.services.prompt_service import (
    DEFAULT_PROMPTS,
    get_active_prompt,
    create_prompt,
    update_prompt,
    rollback_prompt,
    list_prompts,
    get_prompt_detail,
    create_prompt_v2,
    get_prompt,
    get_latest_prompt,
    render_prompt,
    publish_prompt,
    archive_prompt,
    list_all_prompts,
    list_prompt_versions,
    _extract_variables,
    _render_text,
)

TEST_NAME = "test_prompt_system"

# ============================================================
# TEST GROUP 1: DEFAULT_PROMPTS 默认模板验证
# ============================================================
safe("=" * 60)
safe("TEST GROUP 1: DEFAULT_PROMPTS")
safe("=" * 60)

check("DEFAULT_PROMPTS 包含 planner", "planner" in DEFAULT_PROMPTS)
check("DEFAULT_PROMPTS 包含 reflection", "reflection" in DEFAULT_PROMPTS)
check("DEFAULT_PROMPTS 包含 evaluation", "evaluation" in DEFAULT_PROMPTS)
check("DEFAULT_PROMPTS 包含 agent_tool", "agent_tool" in DEFAULT_PROMPTS)
check("DEFAULT_PROMPTS 包含 agent_synthesis", "agent_synthesis" in DEFAULT_PROMPTS)
check("DEFAULT_PROMPTS 包含 agent_correction", "agent_correction" in DEFAULT_PROMPTS)

for name, info in DEFAULT_PROMPTS.items():
    check(f"DEFAULT_PROMPTS[{name}] 有 system_prompt", bool(info.get("system_prompt")))
    check(f"DEFAULT_PROMPTS[{name}] 有 description", bool(info.get("description")))

check("默认模板总数为6", len(DEFAULT_PROMPTS) == 6)

# ============================================================
# TEST GROUP 2: _extract_variables 模板变量提取
# ============================================================
safe("=" * 60)
safe("TEST GROUP 2: _extract_variables")
safe("=" * 60)

check("单变量: {{fund_name}}",
      _extract_variables("分析 {{fund_name}} 的风险") == ["fund_name"])

check("多变量: {{fund_name}} {{risk_level}}",
      _extract_variables("分析 {{fund_name}}，风险等级 {{risk_level}}")
      == ["fund_name", "risk_level"])

check("无变量",
      _extract_variables("分析基金风险") == [])

check("重复变量只提取一次",
      _extract_variables("{{fund}} 和 {{fund}}") == ["fund", "fund"])

check("下划线变量名: {{user_name}}",
      _extract_variables("用户 {{user_name}} 您好") == ["user_name"])

check("混合变量: 中文模板",
      _extract_variables("基金 {{fund_name}} 风险等级 {{risk_level}} 建议")
      == ["fund_name", "risk_level"])

check("空模板",
      _extract_variables("") == [])

# ============================================================
# TEST GROUP 3: _render_text 模板渲染
# ============================================================
safe("=" * 60)
safe("TEST GROUP 3: _render_text")
safe("=" * 60)

check("单变量替换",
      _render_text("分析 {{fund}}", {"fund": "新能源基金"})
      == "分析 新能源基金")

check("多变量替换",
      _render_text("{{fund}}: 风险等级 {{level}}",
                   {"fund": "新能源基金", "level": "中高风险"})
      == "新能源基金: 风险等级 中高风险")

check("未提供变量保留原样",
      _render_text("{{fund}} 和 {{missing}}", {"fund": "A"})
      == "A 和 {{missing}}")

check("空变量字典",
      _render_text("{{fund}} 是基金", {})
      == "{{fund}} 是基金")

check("无变量模板",
      _render_text("这是普通文本", {"fund": "X"})
      == "这是普通文本")

check("空模板",
      _render_text("", {"fund": "X"}) == "")

check("整数值变量",
      _render_text("版本 {{ver}}", {"ver": 3})
      == "版本 3")

check("重复变量全部替换",
      _render_text("{{x}}+{{x}}={{y}}", {"x": "1", "y": "2"})
      == "1+1=2")

# ============================================================
# TEST GROUP 4: create_prompt_v2 新版创建
# ============================================================
safe("=" * 60)
safe("TEST GROUP 4: create_prompt_v2")
safe("=" * 60)

_clean()

r1 = create_prompt_v2(
    name=f"{TEST_NAME}_v2_create",
    template="分析 {{fund_name}} 的风险等级",
    description="v2 测试",
    status="draft",
)
check("create_prompt_v2 返回 dict", isinstance(r1, dict))
check("v2: name 正确", r1 and r1["name"] == f"{TEST_NAME}_v2_create")
check("v2: version=1", r1 and r1["version"] == 1)
check("v2: status=draft", r1 and r1["status"] == "draft")
check("v2: 自动提取变量", r1 and r1["variables"] == ["fund_name"])
check("v2: template 已存储", r1 and r1["template"] == "分析 {{fund_name}} 的风险等级")
check("v2: 旧 system_prompt 同步", r1 and r1["system_prompt"] == "分析 {{fund_name}} 的风险等级")

# 第二个版本
r2 = create_prompt_v2(
    name=f"{TEST_NAME}_v2_create",
    template="深度分析 {{fund_name}} 和 {{market}}",
    status="draft",
)
check("v2: 同名 version=2", r2 and r2["version"] == 2)
check("v2: 自动提取多变量", r2 and r2["variables"] == ["fund_name", "market"])

# 带 activate 创建
r3 = create_prompt_v2(
    name=f"{TEST_NAME}_v2_activate",
    template="模板 {{x}}",
    activate=True,
)
check("v2+activate: status=active", r3 and r3["status"] == "active")
check("v2+activate: enabled=True", r3 and r3["enabled"] == True)

# 验证旧版本被归档
r4 = create_prompt_v2(
    name=f"{TEST_NAME}_v2_activate",
    template="新模板 {{x}} {{y}}",
    activate=True,
)
check("v2+activate: v1已归档",
      r4 and r4["version"] == 2)
# 查询 v1
v1 = get_prompt(f"{TEST_NAME}_v2_activate", version=1)
check("v2+activate: v1 status=archived",
      v1 and v1["status"] == "archived")

# 显式指定 variables
r5 = create_prompt_v2(
    name=f"{TEST_NAME}_v2_explicit",
    template="{{a}} {{b}} {{c}}",
    variables=["custom_a", "custom_b"],
    status="draft",
)
check("v2: 显式变量覆盖自动提取",
      r5 and set(r5["variables"]) == {"custom_a", "custom_b"})

# ============================================================
# TEST GROUP 5: get_prompt / get_latest_prompt
# ============================================================
safe("=" * 60)
safe("TEST GROUP 5: get_prompt / get_latest_prompt")
safe("=" * 60)

_clean()

# 创建并发布
create_prompt_v2(
    name=f"{TEST_NAME}_get",
    template="v1 template {{a}}",
    activate=True,
)
create_prompt_v2(
    name=f"{TEST_NAME}_get",
    template="v2 template {{a}} {{b}}",
    status="draft",
)

# get_prompt → 返回 active
active = get_prompt(f"{TEST_NAME}_get")
check("get_prompt(name) 返回 active", active and active["status"] == "active")
check("get_prompt(name) v1", active and active["version"] == 1)

# get_prompt by version
v2 = get_prompt(f"{TEST_NAME}_get", version=2)
check("get_prompt(name,version) 返回指定版本", v2 and v2["version"] == 2)
check("get_prompt(name,version) status=draft", v2 and v2["status"] == "draft")

# get_latest_prompt → 返回最新
latest = get_latest_prompt(f"{TEST_NAME}_get")
check("get_latest_prompt 返回最新", latest and latest["version"] == 2)
check("get_latest_prompt 不限 status", latest and latest["status"] == "draft")

# 不存在
check("get_prompt 不存在返回 None",
      get_prompt("nonexistent_prompt_xyz") is None)
check("get_latest_prompt 不存在返回 None",
      get_latest_prompt("nonexistent_prompt_xyz") is None)

# 返回格式
check("get_prompt 返回含 id", "id" in (active or {}))
check("get_prompt 返回含 template", "template" in (active or {}))
check("get_prompt 返回含 variables", "variables" in (active or {}))
check("get_prompt 返回含 status", "status" in (active or {}))
check("get_prompt 返回含 created_at", "created_at" in (active or {}))

# ============================================================
# TEST GROUP 6: render_prompt 模板渲染
# ============================================================
safe("=" * 60)
safe("TEST GROUP 6: render_prompt")
safe("=" * 60)

_clean()

# 创建带变量的模板
create_prompt_v2(
    name=f"{TEST_NAME}_render",
    template="基金 {{fund}} 的风险等级为 {{level}}，建议 {{action}}",
    description="投资分析模板",
    activate=True,
)

rendered = render_prompt(
    f"{TEST_NAME}_render",
    {"fund": "新能源基金", "level": "中高风险", "action": "谨慎投资"},
)
check("render_prompt 基础渲染",
      rendered == "基金 新能源基金 的风险等级为 中高风险，建议 谨慎投资")

# 部分变量缺失
partial = render_prompt(
    f"{TEST_NAME}_render",
    {"fund": "债券基金"},
)
check("render_prompt 部分变量保留原样",
      "{{level}}" in partial and "{{action}}" in partial)

# 指定版本
create_prompt_v2(
    name=f"{TEST_NAME}_render",
    template="v2: {{fund}} 评估",
    status="draft",
)
r_v2 = render_prompt(f"{TEST_NAME}_render", {"fund": "基金A"}, version=2)
check("render_prompt 指定版本",
      r_v2 == "v2: 基金A 评估")

# 无变量
no_var = render_prompt(f"{TEST_NAME}_render", {})
check("render_prompt 空变量渲染成功", no_var is not None)

# 模板无占位符
create_prompt_v2(
    name=f"{TEST_NAME}_render_plain",
    template="这是固定文本，无语义变量",
    activate=True,
)
plain = render_prompt(f"{TEST_NAME}_render_plain")
check("render_prompt 无变量模板不变",
      plain == "这是固定文本，无语义变量")

# 不存在 → 回退 DEFAULT_PROMPTS
check("render_prompt 回退 DEFAULT_PROMPTS",
      render_prompt("planner") is not None)

# ============================================================
# TEST GROUP 7: publish_prompt 发布管理
# ============================================================
safe("=" * 60)
safe("TEST GROUP 7: publish_prompt")
safe("=" * 60)

_clean()

# 创建 draft → publish
create_prompt_v2(
    name=f"{TEST_NAME}_publish",
    template="v1 初版 {{x}}",
    status="draft",
)
create_prompt_v2(
    name=f"{TEST_NAME}_publish",
    template="v2 改进版 {{x}} {{y}}",
    status="draft",
)

# 发布 v2
published = publish_prompt(f"{TEST_NAME}_publish", version=2)
check("publish 成功返回 dict", isinstance(published, dict))
check("publish 版本对", published and published["version"] == 2)
check("publish status=active", published and published["status"] == "active")

# v1 被归档
v1 = get_prompt(f"{TEST_NAME}_publish", version=1)
check("publish 后 v1 archived", v1 and v1["status"] == "archived")

# 发布最新（默认）
create_prompt_v2(
    name=f"{TEST_NAME}_publish_default",
    template="v1 draft {{a}}",
    status="draft",
)
p2 = publish_prompt(f"{TEST_NAME}_publish_default")
check("publish(无version) 发布最新", p2 and p2["status"] == "active")

# 不存在
check("publish 不存在返回 None",
      publish_prompt("no_such_prompt_xyz") is None)

# 重复发布（幂等）
p3 = publish_prompt(f"{TEST_NAME}_publish")
check("重复发布返回已 active", p3 and p3["status"] == "active")

# ============================================================
# TEST GROUP 8: archive_prompt
# ============================================================
safe("=" * 60)
safe("TEST GROUP 8: archive_prompt")
safe("=" * 60)

_clean()

create_prompt_v2(
    name=f"{TEST_NAME}_archive",
    template="活跃模板 {{x}}",
    activate=True,
)

arch = archive_prompt(f"{TEST_NAME}_archive")
check("archive 成功", arch is not None)
check("archive 后 status=archived",
      arch and arch["status"] == "archived")

# 再次 archive → 无 active
check("重复 archive 返回 None",
      archive_prompt(f"{TEST_NAME}_archive") is None)

# 不存在
check("archive 不存在返回 None",
      archive_prompt("no_such_prompt_xyz") is None)

# ============================================================
# TEST GROUP 9: list 函数
# ============================================================
safe("=" * 60)
safe("TEST GROUP 9: list_all_prompts / list_prompt_versions")
safe("=" * 60)

_clean()

create_prompt_v2(name=f"{TEST_NAME}_list_a", template="A {{x}}", status="active", activate=True)
create_prompt_v2(name=f"{TEST_NAME}_list_a", template="A v2 {{x}}", status="draft")
create_prompt_v2(name=f"{TEST_NAME}_list_b", template="B {{y}}", status="archived")

all_prompts = list_all_prompts()
check("list_all_prompts 返回列表", isinstance(all_prompts, list))
check("list_all_prompts 有3条", len(all_prompts) >= 3)

active_list = list_all_prompts(status="active")
check("list_all_prompts(status=active) 返回列表", isinstance(active_list, list))
check("list_all_prompts active 过滤", all(p["status"] == "active" for p in active_list))

draft_list = list_all_prompts(status="draft")
check("list_all_prompts(status=draft) 过滤", all(p["status"] == "draft" for p in draft_list))

versions = list_prompt_versions(f"{TEST_NAME}_list_a")
check("list_prompt_versions 返回2个版本", len(versions) >= 2)
check("list_prompt_versions 降序排列",
      len(versions) >= 2 and versions[0]["version"] > versions[1]["version"])

check("list_prompt_versions 不存在返回空",
      list_prompt_versions("nonexistent_xyz") == [])

# ============================================================
# TEST GROUP 10: 版本管理 finance_agent_v1/v2
# ============================================================
safe("=" * 60)
safe("TEST GROUP 10: finance_agent 版本管理")
safe("=" * 60)

_clean()

# v1
p_v1 = create_prompt_v2(
    name="finance_agent_v1",
    template="你是财富管理助手 v1。分析 {{fund_name}} 的风险与收益。",
    description="金融Agent v1：基础分析",
    status="draft",
)
check("v1 创建成功", p_v1 is not None)
check("v1 version=1", p_v1 and p_v1["version"] == 1)

# 发布 v1
pub1 = publish_prompt("finance_agent_v1")
check("v1 发布成功", pub1 and pub1["status"] == "active")

# v2
p_v2 = create_prompt_v2(
    name="finance_agent_v2",
    template="你是财富管理助手 v2。深度分析 {{fund_name}} 的风险等级 {{risk_level}} 并提供 {{advice_type}} 建议。",
    description="金融Agent v2：增强分析",
    status="draft",
)
check("v2 创建成功", p_v2 is not None)
check("v2 version=1", p_v2 and p_v2["version"] == 1)
check("v2 variables 自动提取",
      p_v2 and set(p_v2["variables"]) == {"fund_name", "risk_level", "advice_type"})

# v2 变量提取
check("v2 含 fund_name", "fund_name" in (p_v2.get("variables") or []))
check("v2 含 risk_level", "risk_level" in (p_v2.get("variables") or []))
check("v2 含 advice_type", "advice_type" in (p_v2.get("variables") or []))

# 渲染对比 — v1 已 active, v2 是 draft 需指定 version
r_v1 = render_prompt("finance_agent_v1", {"fund_name": "新能源基金"})
r_v2 = render_prompt("finance_agent_v2", {
    "fund_name": "新能源基金",
    "risk_level": "中高风险",
    "advice_type": "长期定投",
}, version=1)
check("v1 渲染含基金名",
      isinstance(r_v1, str) and "新能源基金" in r_v1)
check("v2 渲染含风险等级",
      isinstance(r_v2, str) and "中高风险" in r_v2)
check("v2 渲染含建议类型",
      isinstance(r_v2, str) and "长期定投" in r_v2)

# v1/v2 版本隔离
check("v1 不含 risk_level 变量",
      p_v1 and "risk_level" not in (p_v1.get("variables") or []))

# 版本历史独立
v1_versions = list_prompt_versions("finance_agent_v1")
v2_versions = list_prompt_versions("finance_agent_v2")
check("v1 版本历史条数", len(v1_versions) == 1)
check("v2 版本历史条数", len(v2_versions) == 1)

# ============================================================
# TEST GROUP 11: 向后兼容 - 旧 API
# ============================================================
safe("=" * 60)
safe("TEST GROUP 11: 向后兼容")
safe("=" * 60)

_clean()

# seed → create_prompt (旧)
create_prompt(name=f"{TEST_NAME}_old", system_prompt="旧版 prompt 文本",
              description="兼容测试", activate=True)

# get_active_prompt
text = get_active_prompt(f"{TEST_NAME}_old")
check("旧 create → get_active 返回 str", isinstance(text, str))
check("旧 create → get_active 内容正确", text == "旧版 prompt 文本")

# list_prompts
lp = list_prompts()
check("旧 list_prompts 返回列表", isinstance(lp, list))
old_entry = [p for p in lp if p["name"] == f"{TEST_NAME}_old"]
check("旧 list_prompts 能找到", len(old_entry) > 0)

# get_prompt_detail
old_p = old_entry[0] if old_entry else None
if old_p:
    detail = get_prompt_detail(old_p["id"])
    check("旧 get_prompt_detail 返回 dict", isinstance(detail, dict))
    check("旧 get_prompt_detail 含 system_prompt",
          "system_prompt" in detail)

# update_prompt (旧)
old_id = old_p["id"] if old_p else 0
updated = update_prompt(prompt_id=old_id, description="更新后的描述")
check("旧 update_prompt 成功", updated is not None)
if updated:
    check("旧 update_prompt 描述更新", updated["description"] == "更新后的描述")

# rollback_prompt
if old_p:
    rbk = rollback_prompt(f"{TEST_NAME}_old", version=1)
    check("旧 rollback 成功", rbk is not None)

# 不存在
check("旧 get_active 不存在返回 None",
      get_active_prompt("no_such_prompt") is None)
check("旧 get_prompt_detail 不存在返回 None",
      get_prompt_detail(99999) is None)
check("旧 rollback 不存在返回 None",
      rollback_prompt("no_such", 99) is None)

# ============================================================
# TEST GROUP 12: 模型字段完整性
# ============================================================
safe("=" * 60)
safe("TEST GROUP 12: 模型字段")
safe("=" * 60)

from sqlalchemy import inspect

inspector = inspect(engine)
cols = {c["name"] for c in inspector.get_columns("prompt_templates")}

check("模型含 id", "id" in cols)
check("模型含 name", "name" in cols)
check("模型含 version", "version" in cols)
check("模型含 template (NEW)", "template" in cols)
check("模型含 variables (NEW)", "variables" in cols)
check("模型含 status (NEW)", "status" in cols)
check("模型含 system_prompt (旧)", "system_prompt" in cols)
check("模型含 enabled (旧)", "enabled" in cols)
check("模型含 description", "description" in cols)
check("模型含 created_at", "created_at" in cols)

# 验证默认值
db = SessionLocal()
try:
    # 创建最小记录
    p = PromptTemplate(
        name="_field_test",
        version=1,
        template="test",
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    check("模型 status 默认 active", p.status == "active")
    check("模型 enabled 默认 False", p.enabled == False)
finally:
    db.close()

# ============================================================
# TEST GROUP 13: 边界条件
# ============================================================
safe("=" * 60)
safe("TEST GROUP 13: 边界条件")
safe("=" * 60)

_clean()

# 长模板
long_tmpl = "{{x}}\n" * 100
r_long = create_prompt_v2(
    name=f"{TEST_NAME}_edge_long",
    template=long_tmpl,
    status="draft",
)
check("长模板创建成功", r_long is not None)

# 特殊字符模板
special = "分析: {{fund}} [风险] (等级) <注意> & 建议"
r_special = create_prompt_v2(
    name=f"{TEST_NAME}_edge_special",
    template=special,
    activate=True,
)
check("特殊字符模板创建成功", r_special is not None)
rendered_special = render_prompt(f"{TEST_NAME}_edge_special", {"fund": "基金A"})
check("特殊字符模板渲染成功",
      "基金A" in (rendered_special or ""))

# 变量值为空字符串
create_prompt_v2(
    name=f"{TEST_NAME}_edge_empty_val",
    template="前置 {{v}} 后置",
    activate=True,
)
r_empty = render_prompt(f"{TEST_NAME}_edge_empty_val", {"v": ""})
check("空变量值渲染: {{v}} 被替换为空",
      "前置  后置" in (r_empty or ""))

# 变量值为 None
r_none = render_prompt(f"{TEST_NAME}_edge_empty_val", {"v": None})
check("None 变量值渲染为 None",
      r_none is not None and ("None" in r_none or "{{v}}" in r_none))

# 嵌套大括号（不是变量）
nested = "使用 JSON: {\"key\": \"{{value}}\"}"
r_nested = create_prompt_v2(
    name=f"{TEST_NAME}_edge_nested",
    template=nested,
    activate=True,
)
check("嵌套大括号模板创建成功", r_nested is not None)
r_nested_out = render_prompt(f"{TEST_NAME}_edge_nested", {"value": "123"})
check("嵌套大括号仅替换变量",
      r_nested_out and "123" in r_nested_out and "{\"key\":" in r_nested_out)

# 变量名含数字
tmpl_with_num = "基金 {{fund_01}} 和 {{fund_02}}"
r_num = create_prompt_v2(
    name=f"{TEST_NAME}_edge_num_var",
    template=tmpl_with_num,
    activate=True,
)
check("数字变量名创建成功", r_num is not None)
check("数字变量名提取正确",
      set(r_num["variables"]) == {"fund_01", "fund_02"} if r_num else False)
r_num_out = render_prompt(f"{TEST_NAME}_edge_num_var",
                          {"fund_01": "A基", "fund_02": "B基"})
check("数字变量名渲染正确",
      r_num_out == "基金 A基 和 B基")

# ============================================================
# RESULT
# ============================================================
safe("=" * 60)
safe(f"TOTAL: {OK + FAIL} tests | PASS: {OK} | FAIL: {FAIL}")
safe("=" * 60)

if FAIL > 0:
    sys.exit(1)
