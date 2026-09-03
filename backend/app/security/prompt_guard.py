"""Prompt Guard：安全编排 + SecurityLog 审计。

职责:
    1. 编排 InputFilter + security_service.sanitize_input → 输入端安全
    2. 编排 OutputFilter + security_service.sanitize_output → 输出端安全
    3. 记录 SecurityLog 到数据库

集成流程:
    Input → security_check_input() → Agent → security_check_output() → Response
"""
import json
from datetime import datetime

from app.db.database import SessionLocal
from app.db.models import SecurityLog
from app.core.logger import get_logger
from app.security.input_filter import InputFilter
from app.security.output_filter import OutputFilter
from app.services.security_service import filter_sensitive_info

logger = get_logger(__name__)


class PromptGuard:
    """企业级 AI 安全网关。"""

    # ---- 输入安全 ----
    @staticmethod
    def check_input(query: str, user_id: int | None = None) -> dict:
        """输入端安全检查。

        调用链:
            1. security_service.sanitize_input() — 旧版兼容 (injection + sensitive filter)
            2. InputFilter.check()               — 新版 (jailbreak + privilege)

        Returns:
            {safe, blocked, block_reason, sanitized_query, warnings, risks}
        """
        from app.services.security_service import sanitize_input

        warnings = []
        all_risks = []

        # 1. 旧版安全 (injection + sensitive filter)
        old = sanitize_input(query)
        if old["warnings"]:
            warnings.extend(old["warnings"])
        if old["blocked"]:
            # 旧版拦截 → 记录日志
            PromptGuard._log(user_id, "injection", old.get("block_reason", "injection"),
                             query, "BLOCK", "high")
            return {
                "safe": False,
                "blocked": True,
                "block_reason": old["block_reason"],
                "sanitized_query": query,
                "warnings": warnings,
                "risks": [{"type": "injection", "level": "high", "reason": old["block_reason"]}],
            }

        # 2. 新版检测 (jailbreak + privilege)
        v2 = InputFilter.check(query)
        if v2["risks"]:
            all_risks.extend(v2["risks"])
            warnings.extend([r["reason"] for r in v2["risks"]])

        # 3. 判断是否拦截
        blocked = v2["blocked"]
        if blocked:
            block_types = [r["type"] for r in v2["risks"] if r["level"] in ("critical", "high")]
            block_reason = v2["block_reason"]
            risk_level = v2["top_risk_level"]

            # 记录日志
            for risk in v2["risks"]:
                PromptGuard._log(user_id, risk["type"], risk["reason"],
                                 query, "BLOCK", risk["level"])

            return {
                "safe": False,
                "blocked": True,
                "block_reason": block_reason,
                "sanitized_query": old["sanitized_query"],
                "warnings": warnings,
                "risks": all_risks,
            }

        # 4. 监控模式: 有风险但没到 block 级别
        for risk in v2["risks"]:
            PromptGuard._log(user_id, risk["type"], risk["reason"],
                             query, "MONITOR", risk["level"])

        return {
            "safe": True,
            "blocked": False,
            "block_reason": "",
            "sanitized_query": old["sanitized_query"],
            "warnings": warnings,
            "risks": all_risks,
        }

    # ---- 输出安全 ----
    @staticmethod
    def check_output(answer: str, query: str = "", user_id: int | None = None) -> dict:
        """输出端安全检查。

        调用链:
            1. OutputFilter.check()               — 新版 (violation + false_return + leak)
            2. security_service.sanitize_output()  — 旧版兼容 (sensitive filter)

        Returns:
            {safe, blocked, block_reason, sanitized_answer, warnings, risks}
        """
        from app.services.security_service import sanitize_output

        warnings = []
        all_risks = []

        # 1. 新版检测
        out = OutputFilter.check(answer)
        if out["risks"]:
            all_risks.extend(out["risks"])
            warnings.extend([r["reason"] for r in out["risks"]])

        # 2. 判断是否拦截
        blocked = out["blocked"]
        if blocked:
            block_reason = out["block_reason"]
            for risk in out["risks"]:
                PromptGuard._log(user_id, risk["type"], risk["reason"],
                                 answer, "BLOCK", risk["level"])

            return {
                "safe": False,
                "blocked": True,
                "block_reason": block_reason,
                "sanitized_answer": answer,
                "warnings": warnings,
                "risks": all_risks,
            }

        # 3. 敏感信息过滤
        cleaned, redacted = sanitize_output(answer)
        if redacted > 0:
            warnings.append(f"已过滤 {redacted} 处敏感信息")
            PromptGuard._log(user_id, "redact", f"filtered {redacted} sensitive fields",
                             answer, "REDACT", "medium")

        # 4. 监控模式
        for risk in out["risks"]:
            PromptGuard._log(user_id, risk["type"], risk["reason"],
                             answer, "MONITOR", risk["level"])

        return {
            "safe": True,
            "blocked": False,
            "block_reason": "",
            "sanitized_answer": cleaned,
            "warnings": warnings,
            "risks": all_risks,
        }

    # ---- 日志写入 ----
    @staticmethod
    def _log(user_id: int | None, risk_type: str, detail: str,
             content: str, action: str, risk_level: str) -> None:
        """写入 SecurityLog 到数据库。"""
        db = SessionLocal()
        try:
            # 不保存触发检测的原文，避免凭据和个人信息进入安全审计表。
            safe_content, _ = filter_sensitive_info(content or "")
            log_entry = SecurityLog(
                user_id=user_id,
                risk_type=risk_type,
                risk_level=risk_level,
                content=safe_content[:500],
                detail=json.dumps({
                    "reason": detail,
                    "action": action,
                    "timestamp": datetime.now().isoformat(),
                }, ensure_ascii=False),
                action=action,
            )
            db.add(log_entry)
            db.commit()
        except Exception as e:
            logger.error("[security.guard] failed to write SecurityLog: %s", e)
            db.rollback()
        finally:
            db.close()

    # ---- 查询日志 ----
    @staticmethod
    def get_logs(user_id: int | None = None, risk_type: str | None = None,
                 risk_level: str | None = None,
                 page: int = 1, page_size: int = 20) -> dict:
        """查询安全日志（分页）。"""
        db = SessionLocal()
        try:
            q = db.query(SecurityLog)
            if user_id:
                q = q.filter(SecurityLog.user_id == user_id)
            if risk_type:
                q = q.filter(SecurityLog.risk_type == risk_type)
            if risk_level:
                q = q.filter(SecurityLog.risk_level == risk_level)

            total = q.count()
            offset = (page - 1) * page_size
            rows = q.order_by(SecurityLog.created_at.desc()).offset(offset).limit(page_size).all()

            items = []
            for r in rows:
                items.append({
                    "id": r.id,
                    "user_id": r.user_id,
                    "risk_type": r.risk_type,
                    "risk_level": r.risk_level,
                    "content": r.content[:200] if r.content else "",
                    "detail": r.detail,
                    "action": r.action,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                })

            return {"total": total, "page": page, "page_size": page_size, "logs": items}
        finally:
            db.close()

    @staticmethod
    def get_log_stats(user_id: int | None = None) -> dict:
        """获取安全日志统计。"""
        db = SessionLocal()
        try:
            q = db.query(SecurityLog)
            if user_id:
                q = q.filter(SecurityLog.user_id == user_id)

            total = q.count()
            blocked = q.filter(SecurityLog.action == "BLOCK").count()
            monitored = q.filter(SecurityLog.action == "MONITOR").count()

            # 按类型统计
            from collections import defaultdict
            type_stats = defaultdict(int)
            for row in q.all():
                type_stats[row.risk_type] += 1

            return {
                "total": total,
                "blocked": blocked,
                "monitored": monitored,
                "redacted": q.filter(SecurityLog.action == "REDACT").count(),
                "by_type": dict(type_stats),
            }
        finally:
            db.close()
