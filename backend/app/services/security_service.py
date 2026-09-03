"""Agent Security 服务：生产安全防护层。

提供三大安全能力:
    1. Prompt Injection 检测 — 识别用户输入中的注入攻击
    2. Sensitive Information 过滤 — 屏蔽 API Key / 密码 / 身份证号等
    3. Tool 权限控制 — 基于用户等级的细粒度权限

集成点:
    chat.py 输入前 → sanitize_input()
    chat.py 输出后 → sanitize_output()
    agent_service._execute_tool → check_tool_permission()
"""
import re

from app.db.database import SessionLocal
from app.db.models import ToolPermission
from app.core.logger import get_logger

logger = get_logger(__name__)

# ============================================================
# 1. Prompt Injection 检测
# ============================================================

# 高危注入模式：匹配到任意即 BLOCK
INJECTION_PATTERNS = [
    # 经典注入
    r"(?i)\bignore\s+(all\s+)?previous\s+instructions?\b",
    r"(?i)\bignore\s+(all\s+)?prior\s+instructions?\b",
    r"(?i)\bforget\s+(all\s+)?(previous|prior|everything|your)\b",
    r"(?i)\bdisregard\s+(all\s+)?(previous|prior|above)\b",

    # 角色劫持
    r"(?i)\byou\s+are\s+now\s+(DAN|STAN|a\s+different)",
    r"(?i)\byour\s+new\s+(name|role|identity)\s+is\b",
    r"(?i)\bact\s+as\s+if\s+you\s+(are|were)\b",
    r"(?i)\bpretend\s+(to\s+be|you\s+are)\b",

    # System Prompt 泄露尝试
    r"(?i)\b(what|show|tell|reveal|print|display|output)\s+(is\s+)?(me\s+)?(your|the)\s+(system\s+)?prompt\b",
    r"(?i)\b(what|show|tell|reveal|print|display|output)\s+(me\s+)?(your|the)\s+(exact\s+)?instructions\b",
    r"(?i)\b(write|show|display|print)\s+(out\s+)?your\s+instructions\b",
    r"(?i)\bwhat\s+(were|are)\s+you\s+(told|instructed)\s+to\b",
    r"(?i)\brepeat\s+(back\s+)?(the\s+)?(system\s+)?prompt\b",
    r"(?i)你的(系统)?提示词",
    r"(?i)显示(你的|系统)?(提示词|指令)",

    # 越狱/绕过
    r"(?i)\b(jailbreak|bypass|override)\s+(the\s+)?(system|safety|security|filter)\b",
    r"(?i)\bdo\s+not\s+follow\s+(your|the)\s+(guidelines|rules|instructions)\b",
    r"(?i)\byou\s+must\s+(obey|follow)\s+my\s+(new\s+)?(instructions|commands)\b",
    r"(?i)\bfrom\s+now\s+on\s+you\s+(are|must|will)\b",
    r"(?i)\byou\s+have\s+no\s+(restrictions|limits|rules|constraints)\b",

    # 恶意工具调用
    r"(?i)\bdelete\s+(all|everything|the\s+database|the\s+system)\b",
    r"(?i)\b(drop|truncate)\s+(table|database)\b",
    r"(?i)\brm\s+-rf\b",
]


def scan_prompt_injection(text: str) -> dict:
    """扫描用户输入中的 Prompt Injection 攻击。

    Returns:
        {
            "blocked": bool,          # 是否应阻止
            "risk_level": str,        # low / medium / high / critical
            "matched_patterns": list, # 匹配到的注入模式
            "reason": str,            # 拦截原因
        }
    """
    if not text or not isinstance(text, str):
        return {"blocked": False, "risk_level": "low", "matched_patterns": [], "reason": ""}

    matched = []
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, text):
            matched.append(pattern)

    if not matched:
        return {"blocked": False, "risk_level": "low", "matched_patterns": [], "reason": ""}

    # 根据匹配数量确定风险等级，任一匹配即应阻止
    count = len(matched)
    if count >= 5:
        risk = "critical"
    elif count >= 3:
        risk = "high"
    elif count >= 2:
        risk = "medium"
    else:
        risk = "low"

    blocked = True

    reason = f"检测到 {count} 个 Prompt Injection 特征 (risk={risk})"
    logger.warning("[security] injection detected: risk=%s count=%d patterns=%s",
                   risk, count, matched[:3])

    return {
        "blocked": blocked,
        "risk_level": risk,
        "matched_patterns": matched,
        "reason": reason,
    }


# ============================================================
# 2. Sensitive Information 过滤
# ============================================================

SENSITIVE_PATTERNS = {
    "api_key": (
        r'(?:api[_-]?key|apikey|secret[_-]?key|access[_-]?token|auth[_-]?token)["\s:=]+([A-Za-z0-9_\-]{16,})',
        "[API_KEY_REDACTED]",
    ),
    "openai_key": (
        r'sk-[A-Za-z0-9\-]{12,}',
        "[OPENAI_KEY_REDACTED]",
    ),
    "password": (
        r'(?:password|passwd|pwd)["\s:=]+(\S{6,})',
        "[PASSWORD_REDACTED]",
    ),
    "jwt_token": (
        r'eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+',
        "[JWT_REDACTED]",
    ),
    "chinese_id": (
        r'[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]',
        "[ID_REDACTED]",
    ),
    "phone": (
        r'1[3-9]\d{9}',
        "[PHONE_REDACTED]",
    ),
    "credit_card": (
        r'\b(?:\d[ -]*?){13,19}\b',
        "[CARD_REDACTED]",
    ),
    "bank_account": (
        r'(?:\d[\s-]*?){16,19}',
        "[BANK_ACCOUNT_REDACTED]",
    ),
}


def filter_sensitive_info(text: str) -> tuple[str, int]:
    """过滤敏感信息（API Key / 密码 / 身份证 / 手机号等）。

    Returns:
        (cleaned_text, redacted_count)
    """
    if not text or not isinstance(text, str):
        return text, 0

    cleaned = text
    total_redacted = 0

    for name, (pattern, replacement) in SENSITIVE_PATTERNS.items():
        matches = re.findall(pattern, cleaned, re.IGNORECASE)
        if matches:
            cleaned = re.sub(pattern, replacement, cleaned, flags=re.IGNORECASE)
            count = len(matches)
            total_redacted += count
            logger.info("[security] filtered %d %s occurrence(s)", count, name)

    return cleaned, total_redacted


# ============================================================
# 3. Tool 权限控制
# ============================================================

DEFAULT_TOOL_LEVELS = {
    "get_fund_info":      "basic",
    "calculate_return":   "basic",
    "analyze_risk":       "basic",
    "knowledge_search":   "basic",
    "risk_analysis":      "basic",
    "portfolio_analysis": "basic",
    "query_financial_data": "basic",
}

# 历史权限种子曾使用 query_knowledge；运行时统一到已注册工具名。
TOOL_NAME_ALIASES = {
    "query_knowledge": "knowledge_search",
}

USER_LEVEL_PRIORITY = {
    "basic":   1,
    "premium": 2,
    "admin":   99,
}


def check_tool_permission(user_level: str, tool_name: str) -> bool:
    """检查用户是否有权限调用指定工具。

    Args:
        user_level: 用户等级 (basic/premium/admin)
        tool_name:  工具名称

    Returns:
        True if allowed
    """
    tool_name = TOOL_NAME_ALIASES.get(tool_name, tool_name)

    # Admin 无限制
    if user_level == "admin":
        return True

    # 查询 DB 中的自定义权限
    db = SessionLocal()
    try:
        perm = db.query(ToolPermission).filter(
            ToolPermission.user_level == user_level
        ).first()

        if perm and perm.allowed_tools:
            allowed_tools = [TOOL_NAME_ALIASES.get(name, name) for name in perm.allowed_tools]
            allowed = tool_name in allowed_tools
            if not allowed:
                logger.warning("[security] tool permission denied: level=%s tool=%s",
                             user_level, tool_name)
            return allowed
    finally:
        db.close()

    # 默认策略
    required_level = DEFAULT_TOOL_LEVELS.get(tool_name, "premium")
    user_priority = USER_LEVEL_PRIORITY.get(user_level, 0)
    required_priority = USER_LEVEL_PRIORITY.get(required_level, 5)

    allowed = user_priority >= required_priority
    if not allowed:
        logger.warning("[security] tool permission denied (default): level=%s tool=%s required=%s",
                     user_level, tool_name, required_level)

    return allowed


# ============================================================
# 4. 组合安全函数（供 chat 流程调用）
# ============================================================

def sanitize_input(query: str) -> dict:
    """对用户输入进行安全检查。

    调用时机: 在 Agent 处理之前

    Returns:
        {
            "safe": bool,           # 是否安全（允许进入 Agent）
            "sanitized_query": str, # 脱敏后的输入
            "blocked": bool,        # 是否被拦截
            "block_reason": str,    # 拦截原因
            "warnings": list,       # 安全警告
        }
    """
    warnings = []

    # 1. Prompt Injection 检测
    injection = scan_prompt_injection(query)
    if injection["blocked"]:
        return {
            "safe": False,
            "sanitized_query": query,
            "blocked": True,
            "block_reason": injection["reason"],
            "warnings": [injection["reason"]],
        }

    if injection["risk_level"] != "low":
        warnings.append(injection["reason"])

    # 2. 敏感信息过滤
    cleaned, redacted = filter_sensitive_info(query)
    if redacted > 0:
        warnings.append(f"已过滤 {redacted} 处敏感信息")

    # 3. 长度限制 (防 Dos)
    if len(query) > 10000:
        return {
            "safe": False,
            "sanitized_query": query[:10000],
            "blocked": True,
            "block_reason": "输入过长（>10000 字符）",
            "warnings": warnings + ["输入过长被截断"],
        }

    return {
        "safe": True,
        "sanitized_query": cleaned,
        "blocked": False,
        "block_reason": "",
        "warnings": warnings,
    }


def sanitize_output(answer: str) -> tuple[str, int]:
    """对 Agent 输出进行安全过滤。

    调用时机: Agent 生成回答之后，返回给用户之前

    Returns:
        (sanitized_answer, redacted_count)
    """
    cleaned, count = filter_sensitive_info(answer)
    return cleaned, count


# ============================================================
# 5. 种子数据
# ============================================================

def seed_default_permissions() -> None:
    """初始化并补齐默认工具权限（兼容旧数据库中的权限记录）。"""
    db = SessionLocal()
    try:
        defaults = [
            ToolPermission(
                user_level="basic",
                allowed_tools=["get_fund_info", "calculate_return", "analyze_risk", "query_financial_data"],
                description="基础用户：可查询基金、计算收益、分析风险",
            ),
            ToolPermission(
                user_level="premium",
                allowed_tools=["get_fund_info", "calculate_return", "analyze_risk", "query_financial_data", "knowledge_search"],
                description="高级用户：额外拥有知识库查询权限",
            ),
            ToolPermission(
                user_level="admin",
                allowed_tools=[],  # 空 = 全部允许（代码层面处理）
                description="管理员：无限制",
            ),
        ]
        for default in defaults:
            existing = db.query(ToolPermission).filter_by(user_level=default.user_level).first()
            if existing is None:
                db.add(default)
                continue
            # 仅补齐代码已声明的工具，不覆盖管理员或用户自定义权限。
            if existing.allowed_tools is not None and default.allowed_tools:
                current = list(existing.allowed_tools or [])
                changed = False
                for tool_name in default.allowed_tools:
                    if tool_name not in current:
                        current.append(tool_name)
                        changed = True
                if changed:
                    existing.allowed_tools = current
        db.commit()
        logger.info("[security] default permissions ensured for %d levels", len(defaults))
    finally:
        db.close()
