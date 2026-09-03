"""Tool 全局生命周期和自定义 Webhook Tool 管理。"""
from __future__ import annotations

import re
import time
from datetime import datetime
from threading import RLock
from urllib.parse import urlparse

import requests

from app.core.logger import get_logger
from app.db.database import SessionLocal
from app.db.models import CustomToolConfig, ToolStatusOverride
from app.services.tools.base_tool import BaseTool, ToolParam

logger = get_logger(__name__)

TOOL_STATUSES = frozenset({"active", "disabled", "deleted"})
PARAM_TYPES = frozenset({"string", "number", "integer", "boolean"})
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{2,99}$")

# ---- 进程内 TTL 缓存：避免每次 LLM 请求 / 工具执行前都查 ToolStatusOverride + CustomToolConfig 两表 ----
_TOOL_STATE_TTL_SECONDS = 5.0
_tool_cache: dict[str, tuple[float, object]] = {}
_tool_cache_lock = RLock()


def _cache_get(key: str):
    with _tool_cache_lock:
        item = _tool_cache.get(key)
        if item is None:
            return None
        ts, value = item
        if time.time() - ts > _TOOL_STATE_TTL_SECONDS:
            _tool_cache.pop(key, None)
            return None
        return value


def _cache_set(key: str, value) -> None:
    with _tool_cache_lock:
        _tool_cache[key] = (time.time(), value)


def invalidate_tool_cache() -> None:
    """管理端修改 Tool 状态后主动失效，使变更立即生效。"""
    with _tool_cache_lock:
        _tool_cache.clear()


def _tool_manager():
    # Lazy import prevents a cycle while the built-in Tool registry is loading.
    from app.services.tools import tool_manager
    return tool_manager


def _normalise_parameters(parameters) -> list[dict]:
    if parameters is None:
        return []
    if not isinstance(parameters, list):
        raise ValueError("parameters 必须是数组")
    result = []
    seen = set()
    for item in parameters:
        if not isinstance(item, dict):
            raise ValueError("每个参数必须是对象")
        name = str(item.get("name", "")).strip()
        if not name or not re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,99}$", name):
            raise ValueError("参数名只能包含字母、数字和下划线")
        if name in seen:
            raise ValueError(f"参数重复: {name}")
        seen.add(name)
        param_type = str(item.get("type", "string")).strip().lower()
        if param_type not in PARAM_TYPES:
            raise ValueError(f"不支持的参数类型: {param_type}")
        result.append({
            "name": name,
            "type": param_type,
            "description": str(item.get("description", ""))[:500],
            "required": bool(item.get("required", False)),
        })
    return result


def _normalise_tags(tags) -> list[str]:
    if tags is None:
        return []
    if not isinstance(tags, list):
        raise ValueError("tags 必须是数组")
    result = []
    for tag in tags:
        text = str(tag).strip()
        if text and text not in result:
            result.append(text[:50])
    return result[:30]


def _validate_webhook_url(value: str | None) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    parsed = urlparse(text)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("webhook_url 必须是 http 或 https 地址")
    return text[:500]


class CustomWebhookTool(BaseTool):
    """从数据库配置构造的自定义 Tool。"""

    def __init__(self, config: CustomToolConfig):
        self.config = config
        self._params = [ToolParam(**item) for item in (config.parameters or [])]

    @property
    def name(self) -> str:
        return self.config.name

    @property
    def description(self) -> str:
        return self.config.description

    @property
    def params(self) -> list[ToolParam]:
        return self._params

    def execute(self, **kwargs) -> dict:
        if self.config.status != "active":
            return {"error": "工具不可用", "error_code": "TOOL_UNAVAILABLE"}
        if not self.config.webhook_url:
            return {"error": "自定义 Tool 未配置执行地址", "error_code": "TOOL_UNAVAILABLE"}
        response = requests.post(self.config.webhook_url, json=kwargs, timeout=(3.0, 15.0))
        response.raise_for_status()
        try:
            value = response.json()
        except ValueError:
            value = {"result": response.text[:2000]}
        return value if isinstance(value, dict) else {"result": value}


def _custom_config(name: str, db=None):
    own_session = db is None
    session = db or SessionLocal()
    try:
        return session.query(CustomToolConfig).filter(CustomToolConfig.name == name).first()
    except Exception as exc:
        logger.warning("[tool-lifecycle] custom config lookup failed: %s", type(exc).__name__)
        return None
    finally:
        if own_session:
            session.close()


def get_tool_state(name: str, db=None) -> dict:
    """返回 Tool 是否存在、来源和当前状态；数据库不可用时内置 Tool 默认 active。"""
    builtin = _tool_manager().get_tool(name) is not None
    if db is None:
        cached = _cache_get(f"state:{name}")
        if cached is not None:
            return dict(cached)
    own_session = db is None
    session = db or SessionLocal()
    try:
        override = session.query(ToolStatusOverride).filter(ToolStatusOverride.tool_name == name).first()
        if override:
            result = {"exists": builtin or True, "builtin": builtin, "status": override.status}
        else:
            custom = session.query(CustomToolConfig).filter(CustomToolConfig.name == name).first()
            if custom:
                result = {"exists": True, "builtin": False, "status": custom.status}
            else:
                result = {"exists": builtin, "builtin": builtin, "status": "active" if builtin else "deleted"}
        if db is None:
            _cache_set(f"state:{name}", result)
        return result
    except Exception as exc:
        logger.warning("[tool-lifecycle] state lookup failed: %s", type(exc).__name__)
        return {"exists": builtin, "builtin": builtin, "status": "active" if builtin else "deleted"}
    finally:
        if own_session:
            session.close()


def resolve_active_tool(name: str, db=None):
    """解析可执行的内置或自定义 Tool；禁用/删除状态返回 None。"""
    state = get_tool_state(name, db=db)
    if state["status"] != "active":
        return None
    builtin = _tool_manager().get_tool(name)
    if builtin is not None:
        return builtin
    custom = _custom_config(name, db=db)
    return CustomWebhookTool(custom) if custom and custom.status == "active" else None


def _serialise_custom(config: CustomToolConfig) -> dict:
    return {
        "name": config.name,
        "display_name": config.display_name,
        "description": config.description,
        "parameters": list(config.parameters or []),
        # AdminTools.vue consumes the compact params array for card display.
        "params": list(config.parameters or []),
        "tags": list(config.tags or []),
        "status": config.status,
        "enabled": config.status == "active",
        "builtin": False,
        "webhook_configured": bool(config.webhook_url),
        "created_at": config.created_at.isoformat() if config.created_at else None,
        "updated_at": config.updated_at.isoformat() if config.updated_at else None,
    }


def list_tool_metadata(*, include_deleted: bool = False, db=None) -> list[dict]:
    """返回管理后台需要的内置和自定义 Tool 元数据。"""
    manager = _tool_manager()
    if db is None:
        cache_key = f"metadata:{include_deleted}"
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached
    own_session = db is None
    session = db or SessionLocal()
    try:
        overrides = {row.tool_name: row.status for row in session.query(ToolStatusOverride).all()}
        custom_rows = session.query(CustomToolConfig).order_by(CustomToolConfig.name).all()
    except Exception as exc:
        logger.warning("[tool-lifecycle] listing database tools failed: %s", type(exc).__name__)
        overrides, custom_rows = {}, []
    finally:
        if own_session:
            session.close()

    result = []
    for tool in manager.list_tools():
        status = overrides.get(tool.name, "active")
        if status == "deleted" and not include_deleted:
            continue
        schema = tool.to_openai_schema()["function"]
        params = [
            {"name": param.name, "type": param.type, "description": param.description,
             "required": param.required}
            for param in (getattr(tool, "params", []) or [])
        ]
        result.append({
            "name": tool.name, "display_name": tool.name, "description": tool.description,
            "parameters": schema["parameters"], "params": params, "tags": [],
            "status": status, "enabled": status == "active", "builtin": True,
        })
    builtin_names = {item["name"] for item in result}
    for config in custom_rows:
        if config.name in builtin_names:
            continue
        if config.status == "deleted" and not include_deleted:
            continue
        result.append(_serialise_custom(config))
    if db is None:
        _cache_set(cache_key, result)
    return result


def get_active_tool_definitions(*, db=None) -> list[dict]:
    """返回当前 active Tool 的 OpenAI function-calling 定义。

    管理后台改变 Tool 状态后，Agent 下一次请求即可看到最新定义；
    ``TOOL_DEFINITIONS`` 静态导出仍保留给旧调用方使用。
    """
    definitions = []
    for item in list_tool_metadata(db=db):
        if item.get("status", "active") != "active":
            continue
        raw_parameters = item.get("parameters")
        if isinstance(raw_parameters, dict) and "properties" in raw_parameters:
            parameters = raw_parameters
        else:
            parameters_list = raw_parameters if isinstance(raw_parameters, list) else item.get("params", [])
            properties = {}
            required = []
            for parameter in parameters_list or []:
                if not isinstance(parameter, dict) or not parameter.get("name"):
                    continue
                name = parameter["name"]
                properties[name] = {
                    "type": parameter.get("type", "string"),
                    "description": parameter.get("description", ""),
                }
                if parameter.get("required"):
                    required.append(name)
            parameters = {"type": "object", "properties": properties, "required": required}
        definitions.append({
            "type": "function",
            "function": {
                "name": item["name"],
                "description": item.get("description", ""),
                "parameters": parameters,
            },
        })
    return definitions


def get_active_planner_schemas(*, db=None) -> list[dict]:
    """返回当前 active Tool 的 Planner 描述，避免规划器使用删除项。"""
    schemas = []
    for item in list_tool_metadata(db=db):
        if item.get("status", "active") != "active":
            continue
        raw_parameters = item.get("parameters")
        parameters_list = raw_parameters if isinstance(raw_parameters, list) else item.get("params", [])
        params = {
            parameter["name"]: f"({parameter.get('type', 'string')}) {parameter.get('description', '')}"
            for parameter in (parameters_list or [])
            if isinstance(parameter, dict) and parameter.get("name")
        }
        schemas.append({"action": item["name"], "description": item.get("description", ""), "params": params})
    return schemas


def create_custom_tool(payload: dict, *, updated_by: int | None = None, db=None) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("请求体必须是对象")
    name = str(payload.get("name", "")).strip()
    display_name = str(payload.get("display_name", "")).strip()
    description = str(payload.get("description", "")).strip()
    if not _NAME_RE.fullmatch(name):
        raise ValueError("工具名称必须以字母开头，并只包含字母、数字和下划线")
    if not display_name or not description:
        raise ValueError("display_name 和 description 不能为空")
    if _tool_manager().get_tool(name) is not None:
        raise ValueError("不能覆盖内置 Tool")
    parameters = _normalise_parameters(payload.get("parameters", []))
    tags = _normalise_tags(payload.get("tags", []))
    webhook_url = _validate_webhook_url(payload.get("webhook_url"))
    own_session = db is None
    session = db or SessionLocal()
    try:
        if session.query(CustomToolConfig).filter(CustomToolConfig.name == name).first():
            raise ValueError("工具名称已存在")
        config = CustomToolConfig(name=name, display_name=display_name[:100],
                                  description=description, parameters=parameters,
                                  webhook_url=webhook_url, tags=tags, status="active")
        session.add(config)
        session.flush()
        invalidate_tool_cache()
        if own_session:
            session.commit()
        return _serialise_custom(config)
    except Exception:
        if own_session:
            session.rollback()
        raise
    finally:
        if own_session:
            session.close()


def update_custom_tool(name: str, payload: dict, *, updated_by: int | None = None, db=None) -> dict:
    own_session = db is None
    session = db or SessionLocal()
    try:
        config = session.query(CustomToolConfig).filter(CustomToolConfig.name == name).first()
        if config is None:
            raise ValueError("自定义 Tool 不存在")
        if not isinstance(payload, dict):
            raise ValueError("请求体必须是对象")
        if "display_name" in payload:
            value = str(payload["display_name"]).strip()
            if not value:
                raise ValueError("display_name 不能为空")
            config.display_name = value[:100]
        if "description" in payload:
            value = str(payload["description"]).strip()
            if not value:
                raise ValueError("description 不能为空")
            config.description = value
        if "parameters" in payload:
            config.parameters = _normalise_parameters(payload["parameters"])
        if "tags" in payload:
            config.tags = _normalise_tags(payload["tags"])
        if "webhook_url" in payload:
            config.webhook_url = _validate_webhook_url(payload["webhook_url"])
        if "status" in payload:
            status = str(payload["status"]).strip().lower()
            if status not in TOOL_STATUSES:
                raise ValueError("status 必须是 active、disabled 或 deleted")
            config.status = status
        config.updated_at = datetime.now()
        session.flush()
        invalidate_tool_cache()
        if own_session:
            session.commit()
        return _serialise_custom(config)
    except Exception:
        if own_session:
            session.rollback()
        raise
    finally:
        if own_session:
            session.close()


def set_tool_status(name: str, status: str, *, updated_by: int | None = None, db=None) -> dict:
    status = str(status).strip().lower()
    if status not in TOOL_STATUSES:
        raise ValueError("status 必须是 active、disabled 或 deleted")
    own_session = db is None
    session = db or SessionLocal()
    try:
        manager_tool = _tool_manager().get_tool(name)
        if manager_tool is None:
            config = session.query(CustomToolConfig).filter(CustomToolConfig.name == name).first()
            if config is None:
                raise ValueError("Tool 不存在")
            config.status = status
            config.updated_at = datetime.now()
            session.flush()
            result = _serialise_custom(config)
        else:
            override = session.query(ToolStatusOverride).filter(ToolStatusOverride.tool_name == name).first()
            if override is None:
                override = ToolStatusOverride(tool_name=name)
                session.add(override)
            override.status = status
            override.updated_by = updated_by
            override.deleted_at = datetime.now() if status == "deleted" else None
            override.updated_at = datetime.now()
            session.flush()
            result = {"name": name, "status": status, "enabled": status == "active", "builtin": True}
        invalidate_tool_cache()
        if own_session:
            session.commit()
        return result
    except Exception:
        if own_session:
            session.rollback()
        raise
    finally:
        if own_session:
            session.close()


def delete_tool(name: str, *, deleted_by: int | None = None, db=None) -> dict:
    return set_tool_status(name, "deleted", updated_by=deleted_by, db=db)


def parse_tool_markdown(text: str) -> dict:
    """解析约定的简单 YAML 风格 front matter，不依赖额外 YAML 包。"""
    if not isinstance(text, str) or not text.strip().startswith("---"):
        raise ValueError("工具文件必须以 --- front matter 开头")
    parts = text.strip().split("---", 2)
    if len(parts) < 3:
        raise ValueError("工具文件 front matter 未闭合")
    metadata, body = parts[1], parts[2]
    result = {"parameters": [], "tags": []}
    current = None
    in_parameters = False
    for raw_line in metadata.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped == "parameters:":
            in_parameters = True
            current = None
            continue
        if in_parameters and stripped.startswith("-"):
            current = {}
            result["parameters"].append(current)
            stripped = stripped[1:].strip()
            if not stripped:
                continue
        if ":" not in stripped:
            continue
        key, value = stripped.split(":", 1)
        key, value = key.strip(), value.strip().strip("\"'")
        target = current if in_parameters and current is not None and (raw_line.startswith(" ") or raw_line.startswith("\t")) else result
        if key == "tags" and target is result:
            result["tags"] = [item.strip() for item in value.split(",") if item.strip()]
        elif key == "required":
            target[key] = value.lower() in {"true", "yes", "1"}
        else:
            target[key] = value
    result["description"] = result.get("description") or body.strip()[:5000]
    return result


def create_tool_from_markdown(raw_bytes: bytes, *, updated_by: int | None = None, db=None) -> dict:
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("工具文件必须使用 UTF-8 编码") from exc
    return create_custom_tool(parse_tool_markdown(text), updated_by=updated_by, db=db)
