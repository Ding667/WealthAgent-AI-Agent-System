import unittest
from unittest.mock import patch

from app.services.tools import tool_manager
from app.services.tools.execution_kernel import tool_execution_kernel


class FakeTool:
    params = []
    def execute(self, **kwargs):
        return {"value": "ok"}


class FakeCustomTool:
    params = []
    def execute(self, **kwargs):
        return {"value": "custom-ok"}


class ToolSystemLogTests(unittest.TestCase):
    def test_unavailable_tool_logs_rejected(self):
        with patch.object(tool_manager, "get_tool", return_value=None), patch("app.services.tools.execution_kernel.record_system_log") as write_log:
            result = tool_execution_kernel.execute("missing", {}, user_id=None, request_id="r")
        self.assertEqual(result["error"], "未知工具: missing")
        self.assertEqual(write_log.call_args.kwargs["event_code"], "tool.call.unavailable")

    def test_success_logs_started_and_completed(self):
        with patch.object(tool_manager, "get_tool", return_value=FakeTool()), patch.object(tool_manager, "execute", return_value={"value": "ok"}), patch("app.services.tools.execution_kernel.check_tool_permission", return_value=True), patch("app.services.tools.execution_kernel.record_system_log") as write_log:
            result = tool_execution_kernel.execute("demo", {"account_number": "secret"}, user_id=None, request_id="r")
        self.assertEqual(result["value"], "ok")
        self.assertEqual([c.kwargs["event_code"] for c in write_log.call_args_list], ["tool.call.started", "tool.call.completed"])
        self.assertNotIn("secret", str(write_log.call_args_list[0].kwargs["detail"]))

    def test_deleted_tool_returns_unavailable(self):
        with patch("app.services.tools.lifecycle.get_tool_state", return_value={
            "exists": True, "builtin": True, "status": "deleted",
        }), patch("app.services.tools.execution_kernel.record_system_log") as write_log:
            result = tool_execution_kernel.execute("calculate_return", {}, user_id=3, request_id="r")

        self.assertEqual(result, {"error": "工具不可用", "error_code": "TOOL_UNAVAILABLE"})
        self.assertEqual(write_log.call_args.kwargs["event_code"], "tool.call.unavailable")
        self.assertEqual(write_log.call_args.kwargs["error_code"], "TOOL_UNAVAILABLE")

    def test_custom_tool_executes_without_static_manager_lookup(self):
        custom = FakeCustomTool()
        with patch("app.services.tools.lifecycle.get_tool_state", return_value={
            "exists": True, "builtin": False, "status": "active",
        }), patch("app.services.tools.lifecycle.resolve_active_tool", return_value=custom), \
                patch.object(tool_manager, "get_tool", return_value=None), \
                patch.object(tool_manager, "execute", side_effect=AssertionError("static manager must not execute custom Tool")), \
                patch("app.services.tools.execution_kernel.check_tool_permission", return_value=True), \
                patch("app.services.tools.execution_kernel.record_system_log") as write_log:
            result = tool_execution_kernel.execute("custom_tool", {}, user_id=3, request_id="r")

        self.assertEqual(result, {"value": "custom-ok"})
        self.assertEqual(
            [call.kwargs["event_code"] for call in write_log.call_args_list],
            ["tool.call.started", "tool.call.completed"],
        )


if __name__ == "__main__":
    unittest.main()
