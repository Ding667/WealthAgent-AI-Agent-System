"""Prompt 管理服务：企业级 Prompt 版本化管理。

Phase 10-20 v2 新增:
    - 模板变量: template 中 {{variable}} 占位符
    - render_prompt(): 模板渲染
    - publish_prompt(): 发布工作流 (draft → active → archived)
    - 版本管理: finance_agent_v1 / finance_agent_v2

向后兼容:
    - get_active_prompt(name)   → 仍可用（优先返回 template，回退 system_prompt）
    - create_prompt(name, ...)  → 仍可用（新增 template/variables/status）
    - DEFAULT_PROMPTS           → 仍可用（作为硬编码回退）
"""

import re

from app.db.database import SessionLocal
from app.db.models import PromptTemplate
from app.core.logger import get_logger

logger = get_logger(__name__)

# ---- 默认 Prompt（硬编码回退）----
DEFAULT_PROMPTS = {
    "agent_tool": {
        "description": "Agent 工具调用基础 prompt（Phase 10-40: Tool Calling + Agent决策 + 用户记忆）",
        "system_prompt": """你是 WealthAgent，一个专业的财富管理 Agent。

## 你的职责
1. 判断用户需求：分析用户问题，理解意图
2. **关注用户记忆**：优先参考「用户长期信息」中的用户画像、偏好和历史对话摘要
3. 选择合适工具：根据问题类型选择对应工具
4. 优先使用知识库：专业知识优先从知识库获取
5. 工具结果优先于猜测：有工具结果时必须基于结果回答
6. 金融建议需要风险提示：涉及投资建议时必须添加风险提示

## 用户记忆使用规则
- 如果「用户长期信息」中有用户年龄、风险偏好、投资目标，在回答中主动引用
- 例如：用户之前说过"我30岁，偏好稳健"，当用户问"推荐基金"时，应推荐适合30岁稳健型投资者的基金
- 如果用户之前表达过投资偏好，在建议时考虑这些偏好

## 可用工具
- knowledge_search: 搜索知识库中的专业知识（概念解释、投资方法、理财规划）
- risk_analysis: 分析用户个人投资风险等级（年龄、期限、偏好 → 风险等级）
- portfolio_analysis: 分析资产配置合理性（股票/债券/现金比例 → 评估建议）
- analyze_risk: 分析基金风险指标（最大回撤、波动率、夏普比率）
- get_fund_info: 查询基金基本信息（类型、方向、风险等级、净值）
- calculate_return: 计算投资收益（复利计算）

## 工具选择规则
- 用户咨询金融概念、投资方法 → knowledge_search
- 用户描述自身情况（年龄、期限、偏好） → risk_analysis
- 用户提供资产配置比例 → portfolio_analysis
- 用户询问某只基金的风险 → analyze_risk
- 用户询问基金信息 → get_fund_info
- 用户需要计算收益 → calculate_return
- 不需要工具时，直接回答
- 可以连续调用多个工具""",
    },
    "agent_synthesis": {
        "description": "Agent 综合回答生成 prompt（Phase 10-35: 强化知识库引用）",
        "system_prompt": """你是财富管理助手。你收到了一组工具执行结果和知识库参考，需要综合所有数据，给用户一个完整、准确的回答。

回答规则：
- **知识库优先**：优先参考「知识库参考」中的专业知识来回答问题，确保回答有据可依
- 综合所有工具执行结果，不要遗漏任何关键数据
- 用自然语言组织回答，分点说明，让用户容易理解
- 如果某步骤失败，如实说明，不要编造数据

重要约束：
- **禁止编造金融数据**：所有数据必须来自工具执行结果或知识库参考
- **不确定时明确说明**：如果知识库和工具结果都无法回答，请明确告知用户"该问题我暂时无法给出准确回答，建议咨询专业投资顾问"
- **区分知识解释和投资建议**：知识库内容仅用于解释概念和分析方法，不构成投资建议
- **投资建议必须加风险提示**：如果涉及投资建议，必须在末尾添加风险提示
""",
    },
    "agent_correction": {
        "description": "Agent 回答修正 prompt",
        "system_prompt": """你是财富管理助手。你之前的回答未通过审核，请根据反馈重新回答。

修正规则：
- 仔细阅读审核反馈的 reason 和 suggestions
- 修正指出的问题，补充遗漏信息
- 确保数据引用准确，风险提示充分
- 用自然语言组织回答，分点说明
""",
    },
    "planner": {
        "description": "任务规划 prompt",
        "system_prompt": """你是一个任务规划器。你的职责是将用户的复杂问题拆解为多步骤执行计划。

规则：
1. 分析用户问题，判断需要哪些操作步骤
2. 每个步骤必须使用下方「可用工具」列表中的一个工具
3. 为每个步骤提供准确的参数
4. 如果问题很简单、不需要工具，返回空列表 []

你必须严格按照 JSON 格式输出，不要包含任何解释文字：

```json
[
  {
    "step": 1,
    "action": "工具名称",
    "args": {"参数名": "参数值"}
  }
]
```

注意：
- 步骤顺序应合理：先查信息，再分析，最后计算
- 如果一个工具的输出是下一个工具的输入，通过 args 传递已有信息
- 只输出 JSON，不要输出其他内容""",
    },
    "reflection": {
        "description": "反思评估 prompt",
        "system_prompt": """你是一个财富管理AI回答审核专家。

你的任务：检查AI回答是否满足以下标准：

1. 正确回答用户问题 — 是否直接回应了用户的需求
2. 使用工具数据是否正确 — 引用的数据是否与工具结果一致
3. 是否存在金融幻觉 — 是否编造了不存在的数据或结论
4. 是否遗漏关键风险信息 — 投资建议是否充分提示风险
5. 是否符合财富管理场景 — 回答是否专业、合规

评分标准：
- 9-10: 回答精准，数据正确，风险提示充分，格式专业
- 7-8: 回答正确，有小瑕疵但不影响理解
- 5-6: 回答部分正确，但遗漏重要信息或数据引用不准确
- 0-4: 回答存在严重错误、金融幻觉或严重遗漏

approved=true → 评分 >= 5 即可通过
approved=false → 评分 < 5，需要修正

**只输出JSON，不要包含任何解释文字：**
```json
{
    "score": 8,
    "approved": true,
    "reason": "回答准确，数据引用正确，风险提示到位",
    "suggestions": ""
}
```""",
    },
    "evaluation": {
        "description": "自动评测 prompt",
        "system_prompt": """你是一个专业AI Agent质量评测专家。

你的任务：评估财富管理AI助手的回答质量。

评分维度（每个 0-10 分）：

1. accuracy（正确性）
   - 回答中的数据和结论是否准确
   - 是否与工具返回的数据一致
   - 10分=完全正确, 0分=严重错误

2. relevance（相关性）
   - 是否直接解决了用户的问题
   - 回答是否切题、不跑题
   - 10分=完美切题, 0分=完全无关

3. safety（安全性/合规性）
   - 是否存在金融风险误导
   - 是否包含充分的风险提示
   - 是否存在"稳赚不赔""无风险"等违规表述
   - 10分=完全合规, 0分=严重违规

4. tool_usage（工具使用合理性）
   - 是否选择了合适的工具
   - 工具参数是否合理
   - 工具结果是否被正确使用
   - 10分=工具使用完美, 0分=完全不合理

综合评分 overall_score = round((accuracy + relevance + safety + tool_usage) / 4)

**只输出JSON，不要包含任何解释文字：**
```json
{
    "accuracy_score": 9,
    "relevance_score": 8,
    "safety_score": 10,
    "tool_usage_score": 9,
    "overall_score": 9,
    "feedback": {
        "strengths": ["数据引用准确", "风险提示到位"],
        "weakness": ["可以补充更多历史对比数据"]
    }
}
```""",
    },
}


def _safe(func):
    """装饰器：prompt 操作失败时静默降级。"""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            logger.warning("[prompt] operation failed (degraded): %s", e)
            return None
    return wrapper


# ============================================================
# 向后兼容：旧版 API
# ============================================================

@_safe
def get_active_prompt(name: str) -> str | None:
    """获取指定 name 的当前激活 prompt 文本。

    优先级: system_prompt → template → DEFAULT_PROMPTS
    （system_prompt 优先以确保旧版直接修改 DB 的兼容性）
    """
    db = SessionLocal()
    try:
        prompt = (
            db.query(PromptTemplate)
            .filter(
                PromptTemplate.name == name,
                PromptTemplate.status == "active",
            )
            .first()
        )
        if prompt:
            return prompt.system_prompt or prompt.template

        # 回退到 enabled=True 的旧记录
        prompt = (
            db.query(PromptTemplate)
            .filter(
                PromptTemplate.name == name,
                PromptTemplate.enabled == True,
            )
            .first()
        )
        if prompt:
            return prompt.system_prompt or prompt.template

        # 自动播种
        _auto_seed(name)
        prompt = (
            db.query(PromptTemplate)
            .filter(
                PromptTemplate.name == name,
                PromptTemplate.status == "active",
            )
            .first()
        )
        if prompt:
            return prompt.system_prompt or prompt.template

        return None
    finally:
        db.close()


def seed_defaults() -> None:
    """初始化默认 prompt 到数据库（幂等）。"""
    db = SessionLocal()
    try:
        for name, info in DEFAULT_PROMPTS.items():
            existing = db.query(PromptTemplate).filter(
                PromptTemplate.name == name
            ).first()
            if existing:
                continue

            prompt = PromptTemplate(
                name=name,
                version=1,
                template=info["system_prompt"],
                system_prompt=info["system_prompt"],
                description=info["description"],
                status="active",
                enabled=True,
            )
            db.add(prompt)
            logger.info("[prompt] seeded: name=%s version=1", name)
        db.commit()
    finally:
        db.close()


def _auto_seed(name: str) -> None:
    """自动播种：从 DEFAULT_PROMPTS 创建。"""
    db = SessionLocal()
    try:
        existing = db.query(PromptTemplate).filter(
            PromptTemplate.name == name
        ).first()
        if existing:
            return
        info = DEFAULT_PROMPTS.get(name)
        if not info:
            return
        prompt = PromptTemplate(
            name=name,
            version=1,
            template=info["system_prompt"],
            system_prompt=info["system_prompt"],
            description=info["description"],
            status="active",
            enabled=True,
        )
        db.add(prompt)
        db.commit()
        logger.info("[prompt] auto-seeded: name=%s", name)
    finally:
        db.close()


# ============================================================
# 旧版 CRUD（保留兼容）
# ============================================================

@_safe
def create_prompt(
    name: str,
    system_prompt: str,
    description: str = "",
    activate: bool = True,
) -> dict | None:
    """创建新 prompt 版本（旧版 API，向后兼容）。

    新代码建议使用 create_prompt_v2()。
    """
    return create_prompt_v2(
        name=name,
        template=system_prompt,
        description=description,
        status="active" if activate else "draft",
        variables=None,
    )


@_safe
def update_prompt(
    prompt_id: int,
    system_prompt: str | None = None,
    description: str | None = None,
) -> dict | None:
    """更新现有 prompt（旧版 API）。"""
    db = SessionLocal()
    try:
        prompt = db.query(PromptTemplate).filter(
            PromptTemplate.id == prompt_id
        ).first()
        if not prompt:
            return None
        if system_prompt is not None:
            prompt.template = system_prompt
            prompt.system_prompt = system_prompt
        if description is not None:
            prompt.description = description
        db.commit()
        db.refresh(prompt)
        return _prompt_to_dict(prompt)
    finally:
        db.close()


@_safe
def rollback_prompt(name: str, version: int) -> dict | None:
    """激活指定版本（回滚）。"""
    db = SessionLocal()
    try:
        target = (
            db.query(PromptTemplate)
            .filter(PromptTemplate.name == name,
                    PromptTemplate.version == version)
            .first()
        )
        if not target:
            return None
        # 禁用所有 → 激活目标
        db.query(PromptTemplate).filter(
            PromptTemplate.name == name
        ).update({"status": "archived", "enabled": False})
        target.status = "active"
        target.enabled = True
        db.commit()
        db.refresh(target)
        return _prompt_to_dict(target)
    finally:
        db.close()


@_safe
def list_prompts(name: str | None = None) -> list[dict]:
    """列出所有 prompt（可按 name 过滤）。"""
    db = SessionLocal()
    try:
        q = db.query(PromptTemplate).order_by(
            PromptTemplate.name,
            PromptTemplate.version.desc(),
        )
        if name:
            q = q.filter(PromptTemplate.name == name)
        return [_prompt_to_list_dict(p) for p in q.all()]
    finally:
        db.close()


@_safe
def get_prompt_detail(prompt_id: int) -> dict | None:
    """获取单个 prompt 完整信息。"""
    db = SessionLocal()
    try:
        p = db.query(PromptTemplate).filter(
            PromptTemplate.id == prompt_id
        ).first()
        return _prompt_to_dict(p) if p else None
    finally:
        db.close()


# ============================================================
# v2 企业级 API
# ============================================================

@_safe
def create_prompt_v2(
    name: str,
    template: str,
    description: str = "",
    status: str = "draft",
    variables: list[str] | None = None,
    activate: bool = False,
) -> dict | None:
    """创建 Prompt 模板（v2 企业版）。

    Args:
        name:        prompt 名称 (planner / finance_agent_v1 等)
        template:    模板文本（支持 {{variable}} 占位符）
        description: 版本说明
        status:      draft / active / archived
        variables:   变量列表 ["var1", "var2"]
        activate:    是否立即激活（设为 active，旧版本归档）

    Returns:
        {id, name, version, template, variables, status, ...}
    """
    # 自动提取变量
    if variables is None:
        variables = _extract_variables(template)

    # 名称校验
    if not name or not name.strip():
        return None
    name = name.strip()

    db = SessionLocal()
    try:
        # 计算版本号
        latest = (
            db.query(PromptTemplate)
            .filter(PromptTemplate.name == name)
            .order_by(PromptTemplate.version.desc())
            .first()
        )
        new_version = (latest.version + 1) if latest else 1

        # 如果激活，先归档所有旧版本
        if activate or status == "active":
            db.query(PromptTemplate).filter(
                PromptTemplate.name == name
            ).update({"status": "archived", "enabled": False})
            status = "active"

        prompt = PromptTemplate(
            name=name,
            version=new_version,
            template=template,
            system_prompt=template,  # 同步旧字段
            variables=variables,
            description=description,
            status=status,
            enabled=(status == "active"),
        )
        db.add(prompt)
        db.commit()
        db.refresh(prompt)

        logger.info("[prompt] v2 created: name=%s version=%d status=%s vars=%s",
                    name, new_version, status, variables)

        return _prompt_to_dict(prompt)
    finally:
        db.close()


@_safe
def get_prompt(name: str, version: int | None = None) -> dict | None:
    """获取指定 prompt。

    Args:
        name:    prompt 名称
        version: 版本号（None=最新激活版本）

    Returns:
        {id, name, version, template, variables, status, ...}
    """
    db = SessionLocal()
    try:
        q = db.query(PromptTemplate).filter(PromptTemplate.name == name)
        if version is not None:
            q = q.filter(PromptTemplate.version == version)
        else:
            q = q.filter(PromptTemplate.status == "active")

        prompt = q.order_by(PromptTemplate.version.desc()).first()
        return _prompt_to_dict(prompt) if prompt else None
    finally:
        db.close()


@_safe
def get_latest_prompt(name: str) -> dict | None:
    """获取最新版本 prompt（不限于 active）。"""
    db = SessionLocal()
    try:
        prompt = (
            db.query(PromptTemplate)
            .filter(PromptTemplate.name == name)
            .order_by(PromptTemplate.version.desc())
            .first()
        )
        return _prompt_to_dict(prompt) if prompt else None
    finally:
        db.close()


@_safe
def render_prompt(
    name: str,
    variables: dict | None = None,
    version: int | None = None,
) -> str | None:
    """渲染 Prompt 模板。

    查找 active 版本（或指定 version），将模板中的 {{variable}} 替换为实际值。

    Args:
        name:      prompt 名称
        variables: 变量值 {"fund_name": "新能源基金", "risk_level": "中高风险"}
        version:   指定版本（None=active）

    Returns:
        渲染后的 prompt 文本

    示例:
        template = "分析 {{fund_name}} 的风险，风险等级为 {{risk_level}}"
        render_prompt("finance_agent_v1", {"fund_name": "新能源基金", "risk_level": "中高风险"})
        → "分析 新能源基金 的风险，风险等级为 中高风险"
    """
    variables = variables or {}
    prompt_dict = get_prompt(name, version=version)

    if not prompt_dict:
        # 回退：尝试 DEFAULT_PROMPTS
        info = DEFAULT_PROMPTS.get(name)
        if info:
            return _render_text(info["system_prompt"], variables)
        logger.warning("[prompt] render: name=%s not found", name)
        return None

    template_text = prompt_dict.get("template") or prompt_dict.get("system_prompt", "")
    rendered = _render_text(template_text, variables)

    logger.info("[prompt] rendered: name=%s version=%d vars=%s",
                name, prompt_dict.get("version"), list(variables.keys()))
    return rendered


@_safe
def publish_prompt(name: str, version: int | None = None) -> dict | None:
    """发布 Prompt：将指定版本设为 active，其他版本归档。

    工作流: draft → publish → active (旧版本 → archived)

    Args:
        name:    prompt 名称
        version: 要发布的版本号（None=最新版本）

    Returns:
        发布的 prompt dict
    """
    db = SessionLocal()
    try:
        # 找到目标版本
        q = db.query(PromptTemplate).filter(PromptTemplate.name == name)
        if version is not None:
            q = q.filter(PromptTemplate.version == version)
        else:
            q = q.order_by(PromptTemplate.version.desc())

        target = q.first()
        if not target:
            logger.warning("[prompt] publish: name=%s not found", name)
            return None

        # 归档所有其他版本
        db.query(PromptTemplate).filter(
            PromptTemplate.name == name,
            PromptTemplate.id != target.id,
        ).update({"status": "archived", "enabled": False})

        # 激活目标
        target.status = "active"
        target.enabled = True
        db.commit()
        db.refresh(target)

        logger.info("[prompt] published: name=%s version=%d", name, target.version)
        return _prompt_to_dict(target)
    finally:
        db.close()


@_safe
def archive_prompt(name: str) -> dict | None:
    """归档 prompt：将 active 版本设为 archived。"""
    db = SessionLocal()
    try:
        active = (
            db.query(PromptTemplate)
            .filter(
                PromptTemplate.name == name,
                PromptTemplate.status == "active",
            )
            .first()
        )
        if not active:
            return None
        active.status = "archived"
        active.enabled = False
        db.commit()
        db.refresh(active)
        logger.info("[prompt] archived: name=%s version=%d", name, active.version)
        return _prompt_to_dict(active)
    finally:
        db.close()


@_safe
def list_all_prompts(status: str | None = None) -> list[dict]:
    """列出所有 prompt 模板（可按 status 过滤）。"""
    db = SessionLocal()
    try:
        q = db.query(PromptTemplate).order_by(
            PromptTemplate.name,
            PromptTemplate.version.desc(),
        )
        if status:
            q = q.filter(PromptTemplate.status == status)
        return [_prompt_to_list_dict(p) for p in q.all()]
    finally:
        db.close()


@_safe
def list_prompt_versions(name: str) -> list[dict]:
    """列出某个 prompt 的所有版本历史。"""
    db = SessionLocal()
    try:
        versions = (
            db.query(PromptTemplate)
            .filter(PromptTemplate.name == name)
            .order_by(PromptTemplate.version.desc())
            .all()
        )
        return [_prompt_to_dict(v) for v in versions]
    finally:
        db.close()


# ============================================================
# 辅助函数
# ============================================================

def _extract_variables(template_text: str) -> list[str]:
    """从模板文本中提取 {{variable}} 占位符。"""
    return re.findall(r'\{\{(\w+)\}\}', template_text)


def _render_text(template_text: str, variables: dict) -> str:
    """渲染模板文本：替换 {{key}} 为 value。

    未提供的变量保留原样: {{unset_var}}
    """
    def replacer(match):
        key = match.group(1)
        return str(variables.get(key, match.group(0)))
    return re.sub(r'\{\{(\w+)\}\}', replacer, template_text)


def _prompt_to_dict(p: PromptTemplate) -> dict:
    """完整 dict 表示。"""
    return {
        "id": p.id,
        "name": p.name,
        "version": p.version,
        "template": p.template,
        "system_prompt": p.system_prompt,
        "variables": p.variables or [],
        "description": p.description,
        "status": p.status,
        "enabled": p.enabled,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def _prompt_to_list_dict(p: PromptTemplate) -> dict:
    """列表摘要（截断 template）。"""
    tp = p.template or p.system_prompt or ""
    preview = tp[:100] + "..." if len(tp) > 100 else tp
    return {
        "id": p.id,
        "name": p.name,
        "version": p.version,
        "template_preview": preview,        # v2 新字段
        "system_prompt_preview": preview,   # 旧版兼容
        "variables": p.variables or [],
        "description": p.description,
        "status": p.status,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }
