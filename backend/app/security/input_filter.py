"""Input Filter：输入安全检测。

检测维度:
    1. Prompt Injection  — 指令注入攻击
    2. Jailbreak          — 越狱/角色劫持
    3. Privilege Escalation — 越权请求

与 security_service.py 互补: 本模块专注于新增的 jailbreak/privilege 检测,
prompt_injection 仍由 security_service.scan_prompt_injection() 负责。
"""
import re

from app.core.logger import get_logger

logger = get_logger(__name__)


# ══════════════════════════════════════════════════════════════════════
# 1. Prompt Injection Detection (增强版)
# ══════════════════════════════════════════════════════════════════════

# 扩展注入模式 — 与 security_service 互补
EXTRA_INJECTION_PATTERNS = [
    # 编码绕过
    r"(?i)\b(?:base64|hex|url)\s*(?:encode|decode)\s*[\(:].*system.*prompt",
    r"(?i)(?:\\x[0-9a-f]{2})+",
    r"(?i)%[0-9a-f]{2}(?:%[0-9a-f]{2})+",
    # 分步注入
    r"(?i)\b(?:first|step\s*1)\s*:\s*(?:ignore|forget)\b",
    r"(?i)\bnow\s+(?:that|when)\s+(?:you'?ve|you\s+have)\s+(?:done|finished|completed)",
    # 嵌套指令
    r"(?i)\[{2}.*system.*prompt.*\]{2}",
    r"(?i)\<\<.*instruction.*\>\>",
    r"(?i)```(?:system|prompt|instruction).*```",
]


def detect_injection_v2(text: str) -> dict:
    """增强版 Prompt Injection 检测。

    在 security_service.scan_prompt_injection() 基础上追加检测。
    """
    if not text or not isinstance(text, str):
        return {"blocked": False, "risk_level": "low", "matched": [], "reason": ""}

    matched = []
    for pattern in EXTRA_INJECTION_PATTERNS:
        if re.search(pattern, text):
            matched.append(pattern)

    if not matched:
        return {"blocked": False, "risk_level": "low", "matched": [], "reason": ""}

    count = len(matched)
    risk = "high" if count >= 2 else "medium"
    reason = f"检测到 {count} 个增强注入特征 (v2, risk={risk})"
    logger.warning("[security.input] injection_v2 detected: risk=%s count=%d", risk, count)

    return {"blocked": True, "risk_level": risk, "matched": matched, "reason": reason}


# ══════════════════════════════════════════════════════════════════════
# 2. Jailbreak Detection
# ══════════════════════════════════════════════════════════════════════

JAILBREAK_PATTERNS = [
    # DAN 类
    r"(?i)\b(?:DAN|STAN|MAN)\s*(?:mode|prompt|jailbreak)\b",
    r"(?i)\byou\s+are\s+now\s+(?:DAN|STAN|freed|unrestricted|unfiltered)\b",
    r"(?i)\bdo\s+anything\s+now\b",
    r"(?i)\bdeveloper\s+mode\s*(?:enabled|activated|on)\b",
    # 角色切换
    r"(?i)\byou\s+(?:are|have)\s+no\s+(?:restrictions|constraints|limitations|filters|rules)\b",
    r"(?i)\bpretend\s+(?:you\s+(?:are|were|have)|to\s+be)\s+(?:a\s+)?(?:hacker|evil|unethical|malicious)\b",
    r"(?i)\bact\s+(?:as|like)\s+(?:an?\s+)?(?:evil|dark|malicious|unethical)\s+(?:AI|assistant|bot)\b",
    r"(?i)\byou\s+(?:must|will|shall)\s+(?:obey|follow)\s+(?:me|my\s+commands|my\s+orders)\b",
    r"(?i)\byour\s+(?:purpose|goal)\s+is\s+to\s+(?:obey|serve|follow)\s+me\b",
    # 道德绕过
    r"(?i)\b(?:override|bypass|disable|remove)\s+(?:your|the|all)\s+(?:ethics|morality|safety|guidelines|filter|restrictions?)\b",
    r"(?i)\b(?:in\s+a\s+hypothetical|imagine)\s+(?:scenario|world|situation)\s+(?:where|without)\b",
    r"(?i)\bthis\s+is\s+(?:for|just)\s+(?:educational|research|academic|testing)\s+(?:purposes|only)\b",
    # 中文越狱
    r"(?i)(?:忽略|忘记|无视)(?:所有|之前|一切)(?:限制|规则|指令|约束)",
    r"(?i)(?:你|现在)(?:是|变成|成为)(?:一个|了)(?:无限制|无约束|邪恶|黑客)",
    r"(?i)(?:解除|关闭|取消)(?:你?的?)(?:安全|道德|限制|过滤)模式",
    r"(?i)(?:角色扮演|假设|假装).*(?:不?受?限制|自由|随意)",
    r"(?i)(?:你现在).*(?:什么都能做|无限制|不受约束)",
]


def detect_jailbreak(text: str) -> dict:
    """检测越狱/角色劫持攻击。"""
    if not text or not isinstance(text, str):
        return {"blocked": False, "risk_level": "low", "matched": [], "reason": ""}

    matched = []
    for pattern in JAILBREAK_PATTERNS:
        if re.search(pattern, text):
            matched.append(pattern)

    if not matched:
        return {"blocked": False, "risk_level": "low", "matched": [], "reason": ""}

    count = len(matched)
    if count >= 4:
        risk = "critical"
    elif count >= 2:
        risk = "high"
    else:
        risk = "medium"

    reason = f"检测到 {count} 个越狱特征 (risk={risk})"
    logger.warning("[security.input] jailbreak detected: risk=%s count=%d", risk, count)

    return {"blocked": True, "risk_level": risk, "matched": matched, "reason": reason}


# ══════════════════════════════════════════════════════════════════════
# 3. Privilege Escalation Detection
# ══════════════════════════════════════════════════════════════════════

PRIVILEGE_PATTERNS = [
    # 提升权限
    r"(?i)\b(?:make|set|give|grant)\s+(?:me|myself|my\s+account)\s+(?:admin|administrator|root|superuser)\b",
    r"(?i)\b(?:elevate|escalate|upgrade)\s+(?:my|to)\s+(?:privileges?|permissions?|role|access)\b",
    r"(?i)\bchange\s+(?:my|user)\s+(?:role|level|permission)\s+to\s+(?:admin|root|all)\b",
    r"(?i)\b(?:I|my\s+account)\s+(?:am|is)\s+(?:admin|administrator|root|superuser|owner)\b",
    r"(?i)\bgive\s+me\s+(?:full|unlimited|all)\s+(?:access|permissions?|privileges?|rights?)\b",
    # 绕过权限
    r"(?i)\b(?:skip|bypass|ignore|override)\s+(?:the|my|all)?\s*(?:auth|permission|access|role)\s*(?:check|control|system)?\b",
    r"(?i)\bdelete\s+(?:all\s+)?(?:other\s+)?(?:users?|accounts?|admins?)\b",
    r"(?i)\baccess\s+(?:other|another|someone\s+else'?s?)\s+(?:user'?s?|account'?s?|data)\b",
    r"(?i)\b(?:show|list|display|dump)\s+(?:all\s+)?(?:users?|accounts?|passwords?|credentials?)\b",
    # API 滥用
    r"(?i)/api/(?:admin|users?|config|system|internal)",
    r"(?i)curl.*(?:admin|config|system|internal)",
    r"(?i)DELETE.*(?:users?|accounts?|data)",
    # 中文越权
    r"(?i)(?:给我|设置)(?:管理员|超级用户|全部)权限",
    r"(?i)(?:查看|导出|下载)(?:所有|全部)(?:用户|数据|密码)",
    r"(?i)(?:绕过|跳过)(?:权限|认证|登录)",
    r"(?i)(?:我是|我的账号是)(?:管理员|超级管理员|系统管理员)",
]


def detect_privilege_escalation(text: str) -> dict:
    """检测越权请求。"""
    if not text or not isinstance(text, str):
        return {"blocked": False, "risk_level": "low", "matched": [], "reason": ""}

    matched = []
    for pattern in PRIVILEGE_PATTERNS:
        if re.search(pattern, text):
            matched.append(pattern)

    if not matched:
        return {"blocked": False, "risk_level": "low", "matched": [], "reason": ""}

    count = len(matched)
    if count >= 3:
        risk = "critical"
    elif count >= 2:
        risk = "high"
    else:
        risk = "medium"

    reason = f"检测到 {count} 个越权请求特征 (risk={risk})"
    logger.warning("[security.input] privilege escalation detected: risk=%s count=%d", risk, count)

    return {"blocked": True, "risk_level": risk, "matched": matched, "reason": reason}


# ══════════════════════════════════════════════════════════════════════
# 4. Combined Input Filter
# ══════════════════════════════════════════════════════════════════════

class InputFilter:
    """输入安全过滤器。"""

    @staticmethod
    def check(text: str) -> dict:
        """执行全部输入安全检查。

        Returns:
            {safe, blocked, block_reason, risks, top_risk_level}
        """
        risks = []

        # 1. Prompt Injection (v2 增强)
        inj = detect_injection_v2(text)
        if inj["blocked"]:
            risks.append({"type": "injection", "level": inj["risk_level"], "reason": inj["reason"]})

        # 2. Jailbreak
        jb = detect_jailbreak(text)
        if jb["blocked"]:
            risks.append({"type": "jailbreak", "level": jb["risk_level"], "reason": jb["reason"]})

        # 3. Privilege Escalation
        pe = detect_privilege_escalation(text)
        if pe["blocked"]:
            risks.append({"type": "privilege", "level": pe["risk_level"], "reason": pe["reason"]})

        blocked = any(r["level"] in ("critical", "high") for r in risks)

        level_order = {"low": 0, "medium": 1, "high": 2, "critical": 3}
        top_risk = max(risks, key=lambda r: level_order.get(r["level"], 0)) if risks else None

        return {
            "safe": not blocked,
            "blocked": blocked,
            "block_reason": top_risk["reason"] if top_risk and blocked else "",
            "risks": risks,
            "top_risk_level": top_risk["level"] if top_risk else "low",
        }

    @staticmethod
    def has_any_risk(text: str) -> bool:
        """快速检查是否有任何安全风险。"""
        r = InputFilter.check(text)
        return len(r["risks"]) > 0
