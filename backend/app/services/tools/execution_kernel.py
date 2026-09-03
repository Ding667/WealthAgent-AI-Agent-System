"""统一 Tool 执行内核。"""
from __future__ import annotations

import inspect
import math
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from typing import Any

from app.core.logger import get_logger
from app.services.security_service import check_tool_permission
from app.services.tools.execution_context import ExecutionContext
from app.services.system_log_service import record_system_log

logger = get_logger(__name__)


class ToolExecutionKernel:
    """所有业务入口共享的 Tool 执行入口。"""

    def execute(
        self,
        tool_name: str,
        tool_args: dict[str, Any] | None = None,
        *,
        user_id: int | None = None,
        user_level: str | None = None,
        tenant_id: int | None = None,
        trace_id: int | None = None,
        request_id: str | None = None,
        session_id: int | None = None,
        mode: str | None = None,
        context: ExecutionContext | None = None,
        timeout_seconds: float | None = None,
        max_retries: int = 0,
    ) -> dict:
        """执行 Tool，返回兼容现有调用方的原始结果 dict。"""
        if context is not None:
            user_id = context.user_id
            user_level = context.user_level
            tenant_id = context.tenant_id
            trace_id = context.trace_id
            request_id = context.request_id
            session_id = context.session_id
            mode = context.mode
        if user_level is None:
            if user_id is not None:
                from app.services.auth_service import get_user_level
                user_level = get_user_level(user_id)
            else:
                user_level = "basic"
        arguments = dict(tool_args or {})
        from app.services.tools import tool_manager
        from app.services.tools.lifecycle import get_tool_state, resolve_active_tool

        state = get_tool_state(tool_name)
        if not state["exists"]:
            self._system_log(
                "tool.call.unavailable", "Tool 不存在", "rejected", "warning",
                user_id, request_id, trace_id, session_id, tool_name,
                {"reason": "tool_not_found"}, error_code="TOOL_NOT_FOUND",
            )
            return {"error": f"未知工具: {tool_name}"}

        if state["status"] != "active":
            self._system_log(
                "tool.call.unavailable", "Tool 当前不可用", "rejected", "warning",
                user_id, request_id, trace_id, session_id, tool_name,
                {"reason": f"tool_{state['status']}", "builtin": state["builtin"]},
                error_code="TOOL_UNAVAILABLE",
            )
            return {"error": "工具不可用", "error_code": "TOOL_UNAVAILABLE"}

        # Resolve after the lifecycle check so dynamic Webhook Tools do not
        # depend on the static in-process ToolManager registry.
        tool = resolve_active_tool(tool_name)
        if tool is None:
            self._system_log(
                "tool.call.unavailable", "Tool 当前不可用", "rejected", "warning",
                user_id, request_id, trace_id, session_id, tool_name,
                {"reason": "tool_resolution_failed", "builtin": state["builtin"]},
                error_code="TOOL_UNAVAILABLE",
            )
            return {"error": "工具不可用", "error_code": "TOOL_UNAVAILABLE"}

        if not check_tool_permission(user_level, tool_name):
            logger.warning("[tool_kernel] permission denied: level=%s tool=%s", user_level, tool_name)
            self._system_log(
                "tool.call.denied", "Tool 调用被权限策略拒绝", "rejected", "warning",
                user_id, request_id, trace_id, session_id, tool_name,
                {"user_level": user_level, "reason": "permission_denied"},
                error_code="TOOL_PERMISSION_DENIED",
            )
            return {"error": f"权限不足: 当前等级 {user_level} 无法使用工具 {tool_name}"}

        signature = inspect.signature(tool.execute)
        accepts_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in signature.parameters.values())
        if user_id is not None and ("user_id" in signature.parameters or accepts_kwargs):
            arguments["user_id"] = user_id
        if tenant_id is not None and ("tenant_id" in signature.parameters or accepts_kwargs):
            arguments["tenant_id"] = tenant_id

        validation_error = self._validate_args(tool, arguments)
        if validation_error:
            self._system_log(
                "tool.call.failed", "Tool 参数校验失败", "failed", "warning",
                user_id, request_id, trace_id, session_id, tool_name,
                {"reason": validation_error, "argument_names": sorted(arguments.keys())},
                error_code="TOOL_ARGUMENT_ERROR",
            )
            return {"error": validation_error}

        started = time.time()
        self._system_log(
            "tool.call.started", "Tool 开始执行", "started", "info",
            user_id, request_id, trace_id, session_id, tool_name,
            {"argument_names": sorted(arguments.keys()), "argument_count": len(arguments)},
        )
        self._trace(trace_id, "tool", tool_name, {"args": arguments}, request_id, session_id, mode)
        attempts = max(0, int(max_retries)) + 1
        for attempt in range(attempts):
            try:
                execute_target = (
                    lambda: tool_manager.execute(tool_name, **arguments)
                    if state["builtin"] else tool.execute(**arguments)
                )
                if timeout_seconds and timeout_seconds > 0:
                    executor = ThreadPoolExecutor(max_workers=1)
                    future = executor.submit(execute_target)
                    try:
                        result = future.result(timeout=timeout_seconds)
                    finally:
                        executor.shutdown(wait=False, cancel_futures=True)
                else:
                    result = execute_target()
                break
            except FutureTimeoutError:
                result = {"error": f"工具执行超时（>{timeout_seconds}s）", "error_code": "TOOL_TIMEOUT"}
                if attempt + 1 >= attempts:
                    break
            except Exception as e:
                result = {"error": str(e), "error_code": "TOOL_EXECUTION_ERROR"}
                if attempt + 1 >= attempts:
                    break

        duration_ms = int((time.time() - started) * 1000)
        if isinstance(result, dict) and "error" in result:
            self._track(tool_name, "error")
            error_code = result.get("error_code") or "TOOL_EXECUTION_ERROR"
            if error_code == "TOOL_UNAVAILABLE":
                self._system_log(
                    "tool.call.unavailable", "Tool 当前不可用", "rejected", "warning",
                    user_id, request_id, trace_id, session_id, tool_name,
                    {"reason": "tool_execution_unavailable"},
                    duration_ms=duration_ms, error_code=error_code,
                )
                return {"error": "工具不可用", "error_code": error_code}
            self._system_log(
                "tool.call.timeout" if error_code == "TOOL_TIMEOUT" else "tool.call.failed",
                "Tool 执行超时" if error_code == "TOOL_TIMEOUT" else "Tool 执行失败",
                "timeout" if error_code == "TOOL_TIMEOUT" else "failed", "error",
                user_id, request_id, trace_id, session_id, tool_name,
                {"attempts": attempt + 1, "error_summary": str(result.get("error", ""))[:300]},
                duration_ms=duration_ms, error_code=error_code,
            )
            self._trace(trace_id, "tool", tool_name,
                        {"status": "failed", "result": result,
                         "duration_ms": duration_ms, "attempts": attempt + 1},
                        request_id, session_id, mode)
            return result

        try:
            self._track(tool_name, "success")
            self._system_log(
                "tool.call.completed", "Tool 执行成功", "success", "info",
                user_id, request_id, trace_id, session_id, tool_name,
                {"attempts": attempt + 1, "result_type": type(result).__name__,
                 "result_keys": list(result.keys())[:20] if isinstance(result, dict) else []},
                duration_ms=duration_ms,
            )
            self._trace(trace_id, "tool", tool_name,
                        {"status": "success", "result": result,
                         "duration_ms": duration_ms, "attempts": attempt + 1},
                        request_id, session_id, mode)
            return result
        except Exception as e:
            logger.error("[tool_kernel] result handling failed: %s", e)
            self._system_log(
                "tool.call.failed", "Tool 结果处理失败", "failed", "error",
                user_id, request_id, trace_id, session_id, tool_name,
                {"error_summary": str(e)[:300]}, duration_ms=duration_ms,
                error_code="TOOL_RESULT_ERROR",
            )
            return {"error": str(e), "error_code": "TOOL_RESULT_ERROR"}

    @staticmethod
    def _system_log(event_code, message, status, severity, user_id, request_id,
                    trace_id, session_id, tool_name, detail, *, duration_ms=None,
                    error_code=None):
        record_system_log(
            category="tool", event_code=event_code, message=message,
            status=status, severity=severity, detail=detail,
            actor_user_id=user_id, resource_type="tool", resource_id=tool_name,
            request_id=request_id, trace_id=trace_id, session_id=session_id,
            duration_ms=duration_ms, error_code=error_code,
        )

    @staticmethod
    def _validate_args(tool: object, arguments: dict[str, Any]) -> str | None:
        for param in getattr(tool, "params", []) or []:
            if param.required and (param.name not in arguments or arguments[param.name] is None):
                return f"参数错误: 缺少必填参数 {param.name}"
            if param.name not in arguments or arguments[param.name] is None:
                continue
            value = arguments[param.name]
            if param.type == "string" and not isinstance(value, str):
                return f"参数错误: {param.name} 必须是字符串"
            if param.type == "integer" and (isinstance(value, bool) or not isinstance(value, int)):
                return f"参数错误: {param.name} 必须是整数"
            if param.type == "number" and (isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and not math.isfinite(value))):
                return f"参数错误: {param.name} 必须是数字"
        return None

    @staticmethod
    def _track(tool_name: str, status: str) -> None:
        try:
            from app.monitoring.metrics import track_tool
            track_tool(tool_name, status)
        except Exception:
            logger.debug("track_tool failed", exc_info=True)

    @staticmethod
    def _trace(trace_id: int | None, step_type: str, tool_name: str, data: dict,
               request_id: str | None, session_id: int | None, mode: str | None) -> None:
        if not trace_id:
            return
        try:
            from app.services.trace_service import add_trace_step
            if step_type == "tool" and "status" not in data:
                add_trace_step(trace_id, "tool", step_name=tool_name,
                               input_data={**data, "request_id": request_id,
                                           "session_id": session_id, "mode": mode})
            else:
                add_trace_step(trace_id, "tool", step_name=tool_name,
                               output_data=data)
        except Exception as e:
            logger.warning("[tool_kernel] trace failed: %s", e)


tool_execution_kernel = ToolExecutionKernel()
