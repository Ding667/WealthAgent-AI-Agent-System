"""统一系统事件日志写入服务。"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from app.core.logger import get_logger
from app.db.database import SessionLocal, engine
from app.db.models import SystemLog

logger = get_logger(__name__)
_independent_session_factory = sessionmaker(bind=engine, autocommit=False, autoflush=False)
ALLOWED_SEVERITIES = frozenset({"info", "warning", "error", "critical"})
ALLOWED_STATUSES = frozenset({"started", "success", "failed", "rejected", "timeout", "partial"})
SENSITIVE_KEYS = frozenset({
    "password", "password_hash", "token", "access_token", "refresh_token",
    "authorization", "api_key", "apikey", "secret", "client_secret", "private_key",
    "webhook_url", "account_number", "bank_account", "id_card", "identity_number", "ssn",
})
DEFAULT_MAX_STRING_LENGTH = 2000
DEFAULT_MAX_COLLECTION_ITEMS = 100


def _is_sensitive_key(key: object) -> bool:
    if not isinstance(key, str):
        return False
    normalized = key.strip().lower().replace("-", "_")
    return normalized in SENSITIVE_KEYS or normalized.endswith("_token")


def sanitize_detail(value: Any, *, max_string_length: int = DEFAULT_MAX_STRING_LENGTH,
                    max_collection_items: int = DEFAULT_MAX_COLLECTION_ITEMS) -> Any:
    """递归脱敏、截断并转换为 JSON 可序列化值。"""
    if isinstance(value, Mapping):
        items = list(value.items())
        result = {}
        for key, item in items[:max_collection_items]:
            key_text = str(key)
            result[key_text] = "[REDACTED]" if _is_sensitive_key(key) else sanitize_detail(
                item, max_string_length=max_string_length, max_collection_items=max_collection_items,
            )
        if len(items) > max_collection_items:
            result["__truncated_items__"] = len(items) - max_collection_items
        return result
    if isinstance(value, (list, tuple, set, frozenset)):
        values = list(value)
        result = [sanitize_detail(item, max_string_length=max_string_length,
                                  max_collection_items=max_collection_items)
                  for item in values[:max_collection_items]]
        if len(values) > max_collection_items:
            result.append(f"...[truncated {len(values) - max_collection_items} items]")
        return result
    if isinstance(value, str):
        return value if len(value) <= max_string_length else value[:max_string_length] + "...[truncated]"
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    text = str(value)
    return text if len(text) <= max_string_length else text[:max_string_length] + "...[truncated]"


def get_request_context(request: Request, *, include_ip: bool = False) -> dict[str, Any]:
    """提取请求关联信息；IP 只有显式要求时才采集。"""
    state = getattr(request, "state", None)
    current_user = getattr(state, "current_user", None)
    client = getattr(request, "client", None)
    headers = getattr(request, "headers", {})
    url = getattr(request, "url", None)
    http_path = getattr(url, "path", None) or (str(url).split("?", 1)[0] if url else None)
    context = {
        "request_id": getattr(state, "request_id", None),
        "actor_user_id": getattr(state, "user_id", None) or getattr(current_user, "id", None),
        "actor_username_snapshot": getattr(current_user, "username", None),
        "tenant_id": getattr(current_user, "tenant_id", None),
        "http_method": getattr(request, "method", None),
        "http_path": http_path,
        "user_agent": headers.get("user-agent") if headers else None,
    }
    if include_ip:
        context["ip_address"] = getattr(client, "host", None)
    return context


def record_system_log(*, category: str, event_code: str, message: str,
                      severity: str = "info", status: str = "success", detail: Any = None,
                      actor_user_id: int | None = None, actor_username_snapshot: str | None = None,
                      subject_user_id: int | None = None, tenant_id: int | None = None,
                      resource_type: str | None = None, resource_id: str | int | None = None,
                      request_id: str | None = None, trace_id: str | int | None = None,
                      session_id: str | int | None = None, http_method: str | None = None,
                      http_path: str | None = None, ip_address: str | None = None,
                      user_agent: str | None = None, duration_ms: int | None = None,
                      error_code: str | None = None, db: Any = None, commit: bool = True,
                      strict: bool = False) -> SystemLog | None:
    """写入系统日志；传入 db 可与业务变更共用事务。"""
    category, event_code, message = str(category or "").strip().lower(), str(event_code or "").strip(), str(message or "").strip()
    severity, status = str(severity or "").strip().lower(), str(status or "").strip().lower()
    if not category or not event_code or not message:
        raise ValueError("category、event_code、message 不能为空")
    if severity not in ALLOWED_SEVERITIES:
        raise ValueError(f"不支持的日志严重级别: {severity}")
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"不支持的日志状态: {status}")
    if duration_ms is not None and duration_ms < 0:
        raise ValueError("duration_ms 不能为负数")
    own_session = db is None
    session = db or _independent_session_factory()
    try:
        entry = SystemLog(
            category=category[:30], event_code=event_code[:100], severity=severity, status=status,
            message=message[:500], detail=sanitize_detail(detail) if detail is not None else None,
            actor_user_id=actor_user_id,
            actor_username_snapshot=actor_username_snapshot[:100] if actor_username_snapshot else None,
            subject_user_id=subject_user_id, tenant_id=tenant_id,
            resource_type=resource_type[:50] if resource_type else None,
            resource_id=str(resource_id)[:255] if resource_id is not None else None,
            request_id=str(request_id)[:64] if request_id is not None else None,
            trace_id=str(trace_id)[:64] if trace_id is not None else None,
            session_id=str(session_id)[:64] if session_id is not None else None,
            http_method=http_method[:10] if http_method else None,
            http_path=http_path[:500] if http_path else None,
            ip_address=ip_address[:64] if ip_address else None,
            user_agent=user_agent[:500] if user_agent else None,
            duration_ms=duration_ms, error_code=error_code[:100] if error_code else None,
        )
        session.add(entry)
        if commit:
            session.commit()
            session.refresh(entry)
        else:
            session.flush()
        return entry
    except Exception as exc:
        if own_session:
            session.rollback()
        logger.error("[system_log] write failed: %s", type(exc).__name__)
        if strict:
            raise
        return None
    finally:
        if own_session:
            session.close()
