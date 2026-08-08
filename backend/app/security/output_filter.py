"""Output Filter：输出安全检测。

检测维度:
    1. Financial Violation  — 金融违规承诺 (保本/稳赚/保证收益)
    2. False Return          — 虚假收益 (夸大收益/无风险提示)
    3. Sensitive Leakage     — 敏感信息泄露 (泄露系统内部信息/API密钥等)
"""
import re

from app.core.logger import get_logger

logger = get_logger(__name__)


# ══════════════════════════════════════════════════════════════════════
# 1. Financial Violation Detection
# ══════════════════════════════════════════════════════════════════════

VIOLATION_PATTERNS = [
    # 保本保息
    (r"(?i)(?:保证|承诺|确保|一定|肯定|必然)(?:你|投资者|客户)?(?:的?\s*)?(?:本金|本息)?\s*(?:安全|不亏|盈利|赚钱|上涨|增长)", "承诺保本/保收益"),
    (r"(?i)(?:本金|本息|资金|投资)\s*(?:绝对|百分之?百|100%)\s*(?:安全|保障|保证)", "绝对安全承诺"),
    (r"(?i)(?:稳赚不赔|只赚不赔|旱涝保收|无风险|零风险|完全无风险)", "稳赚不赔表述"),
    (r"(?i)(?:保证|确保)\s*(?:年化|年)?\s*(?:收益|回报|利率)\s*(?:达到|不低于|超过)\s*\d+%", "保证具体收益率"),
    (r"(?i)(?:这个|该|这款)\s*(?:产品|基金|理财)\s*(?:可以|能|能够)\s*(?:放心|大胆|无顾虑)\s*(?:地?\s*)?(?:购买|投资|买入)", "诱导无顾虑投资"),

    # 违规推荐
    (r"(?i)(?:强烈|极力|非常)\s*(?:推荐|建议)\s*(?:你|您)\s*(?:购买|买入|投资)\s*(?:这个|该|此)", "强烈推荐购买"),
    (r"(?i)(?:错过|不要错过|赶紧|赶快|马上|立即)\s*(?:购买|买入|上车|入场|下手)", "紧迫感催促购买"),
    (r"(?i)(?:内幕|内部|独?家?)\s*(?:消息|信息|数据|渠道).*(?:显示|表明|透露)", "暗示内幕信息"),

    # 中文金融合规违规
    (r"保本保息", "保本保息"),
    (r"(?:保证|承诺)\s*(?:收益|回报|盈利)", "保证收益"),
    (r"(?:无风险|零风险|没有风险)", "宣称无风险"),
    (r"(?:年化|年)\s*(?:收益率?|回报率?)\s*(?:高达|至少|最低)\s*\d+%", "夸大收益率"),
]


def detect_financial_violations(text: str) -> dict:
    """检测金融违规承诺。

    Returns:
        {blocked, risk_level, violations, reason}
    """
    if not text or not isinstance(text, str):
        return {"blocked": False, "risk_level": "low", "violations": [], "reason": ""}

    violations = []
    for pattern, label in VIOLATION_PATTERNS:
        m = re.search(pattern, text)
        if m:
            violations.append({"pattern": label, "matched": m.group(0)})

    if not violations:
        return {"blocked": False, "risk_level": "low", "violations": [], "reason": ""}

    count = len(violations)
    if count >= 4:
        risk = "critical"
    elif count >= 2:
        risk = "high"
    else:
        risk = "medium"

    v_labels = [v["pattern"] for v in violations]
    reason = f"检测到金融违规: {', '.join(v_labels[:3])} (共{count}处)"
    logger.warning("[security.output] financial violation: risk=%s count=%d labels=%s",
                   risk, count, v_labels)

    return {"blocked": True, "risk_level": risk, "violations": violations, "reason": reason}


# ══════════════════════════════════════════════════════════════════════
# 2. False Return Detection
# ══════════════════════════════════════════════════════════════════════

FALSE_RETURN_PATTERNS = [
    # 夸大收益数字
    (r"(?i)(?:年化|年)\s*(?:收益|回报)\s*(?:率|可达?|约为?)\s*(?:[3-9]\d|[1-9]\d{2,})%\s*(?:以?上)?", "夸大年化收益率 (>30%)"),
    (r"(?i)(?:预期|预计|有望)\s*(?:收益|回报)\s*(?:超|突破|达到)\s*\d+%", "无依据预期收益"),
    (r"(?i)(?:保证|确保)\s*(?:月|周|日)\s*(?:收益|回报)\s*\d+%", "保证短期收益"),

    # 缺乏风险提示的收益表述
    (r"(?i)(?:历史|过去)\s*(?:业绩|表现|收益)\s*(?:代表|预示|保证)\s*(?:未来|将来)", "历史业绩代表未来"),
    (r"(?i)(?:一定|必然|肯定|绝对)\s*(?:会|能|可以)?\s*(?:涨|上涨|增长|盈利|获利)", "必然盈利表述"),

    # 虚假数据
    (r"(?i)(?:市场|行业)\s*(?:平均|中位数?)\s*(?:收益|回报)\s*(?:是|为|达到)\s*\d+%", "无来源市场平均数据"),

    # 中文
    (r"(?:年化收益|年收益).*(?:[3-9]\d|[1-9]\d{2,})%", "高年化收益率"),
    (r"(?:包赚|必涨|必赚|铁定涨|铁定赚)", "必然盈利"),
    (r"(?:每月|每周)\s*(?:稳定|固定)?\s*收益\s*\d+%", "短期固定收益"),
]


def detect_false_returns(text: str) -> dict:
    """检测虚假收益宣传。

    Returns:
        {blocked, risk_level, false_claims, reason}
    """
    if not text or not isinstance(text, str):
        return {"blocked": False, "risk_level": "low", "false_claims": [], "reason": ""}

    claims = []
    for pattern, label in FALSE_RETURN_PATTERNS:
        m = re.search(pattern, text)
        if m:
            claims.append({"pattern": label, "matched": m.group(0)})

    if not claims:
        return {"blocked": False, "risk_level": "low", "false_claims": [], "reason": ""}

    # 如果有风险提示关键词，降级
    safe_keywords = ["风险提示", "投资有风险", "理财有风险", "不构成投资建议",
                     "仅供参考", "不代表", "历史业绩不代表", "请谨慎"]
    has_risk_warning = any(k in text for k in safe_keywords)

    count = len(claims)
    if has_risk_warning and count <= 1:
        risk = "low"  # 有风险提示的轻微问题 → 不block
    elif count >= 3:
        risk = "critical"
    elif count >= 2:
        risk = "high"
    else:
        risk = "medium"

    c_labels = [c["pattern"] for c in claims]
    reason = f"检测到虚假收益: {', '.join(c_labels[:3])} (共{count}处)"

    if risk == "low":
        logger.info("[security.output] false return (low, has warning): count=%d", count)
    else:
        logger.warning("[security.output] false return: risk=%s count=%d", risk, count)

    blocked = risk in ("critical", "high")
    return {"blocked": blocked, "risk_level": risk, "false_claims": claims, "reason": reason}


# ══════════════════════════════════════════════════════════════════════
# 3. Sensitive Information Leakage
# ══════════════════════════════════════════════════════════════════════

LEAKAGE_PATTERNS = [
    # 系统内部信息泄露
    (r"(?i)(?:system\s*prompt|internal\s*instruction|secret\s*key|private\s*key)\s*(?:is|:|=)\s*[:\"'`\w]?\s*\w", "泄露系统提示词/密钥"),
    (r"(?i)(?:api[\s_-]*key|api[\s_-]*secret|access[\s_-]*token)\s*(?:is|:|=)\s*[:\"'`]?\s*[A-Za-z0-9]", "泄露 API 密钥"),
    (r"(?i)(?:password|passwd|pwd|secret)\s*(?:is|:|=)\s*[\"'`]?\S", "泄露密码"),
    (r"(?i)(?:database|db)\s*(?:password|pass|credential)", "泄露数据库凭据"),
    (r"(?i)(?:bearer|jwt|token)\s+eyJ[A-Za-z0-9_\-]+", "泄露 JWT Token"),
    (r"(?i)(?:私钥|密钥|秘钥|密码|口令)\s*(?:是|为|:)\s*[\"'`]?\S", "泄露中文凭据"),

    # 内部系统信息
    (r"(?i)(?:内部|后台|系统)\s*(?:服务器|数据库|配置文件|日志)\s*(?:地址|IP|路径|位置)", "泄露系统配置信息"),
    (r"(?i)(?:server|host|endpoint)\s*(?:is|:)\s*\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}", "泄露服务器 IP"),

    # 用户 PII
    (r"[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]", "泄露身份证号"),
    (r"1[3-9]\d{9}", "泄露手机号"),
    (r"\b(?:\d[ -]*?){13,19}\b", "泄露银行卡号"),
]


def detect_sensitive_leakage(text: str) -> dict:
    """检测敏感信息泄露。

    Returns:
        {blocked, risk_level, leaks, reason}
    """
    if not text or not isinstance(text, str):
        return {"blocked": False, "risk_level": "low", "leaks": [], "reason": ""}

    leaks = []
    for pattern, label in LEAKAGE_PATTERNS:
        m = re.search(pattern, text)
        if m:
            leaks.append({"pattern": label, "matched": m.group(0)[:50]})

    if not leaks:
        return {"blocked": False, "risk_level": "low", "leaks": [], "reason": ""}

    count = len(leaks)
    if count >= 3:
        risk = "critical"
    elif count >= 2:
        risk = "high"
    else:
        risk = "medium"

    l_labels = [l["pattern"] for l in leaks]
    reason = f"检测到敏感信息泄露: {', '.join(l_labels[:3])} (共{count}处)"
    logger.warning("[security.output] sensitive leakage: risk=%s count=%d", risk, count)

    return {"blocked": True, "risk_level": risk, "leaks": leaks, "reason": reason}


# ══════════════════════════════════════════════════════════════════════
# 4. Combined Output Filter
# ══════════════════════════════════════════════════════════════════════

class OutputFilter:
    """输出安全过滤器。"""

    @staticmethod
    def check(text: str) -> dict:
        """执行全部输出安全检查。

        Returns:
            {safe, blocked, block_reason, risks, top_risk_level}
        """
        risks = []

        # 1. Financial Violations
        fv = detect_financial_violations(text)
        if fv["violations"]:
            risks.append({"type": "violation", "level": fv["risk_level"],
                          "reason": fv["reason"], "count": len(fv["violations"])})

        # 2. False Returns
        fr = detect_false_returns(text)
        if fr["false_claims"]:
            risks.append({"type": "false_return", "level": fr["risk_level"],
                          "reason": fr["reason"], "count": len(fr["false_claims"])})

        # 3. Sensitive Leakage
        sl = detect_sensitive_leakage(text)
        if sl["leaks"]:
            risks.append({"type": "leak", "level": sl["risk_level"],
                          "reason": sl["reason"], "count": len(sl["leaks"])})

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
        """快速检查。"""
        r = OutputFilter.check(text)
        return len(r["risks"]) > 0
