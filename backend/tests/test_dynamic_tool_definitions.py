import unittest
from unittest.mock import patch

from app.api.routes import chat_stream
from app.services import agent_service, planner_service


class DynamicToolDefinitionTests(unittest.TestCase):
    def test_agent_uses_current_active_definitions(self):
        definitions = [{"type": "function", "function": {"name": "active_custom"}}]
        response = {"choices": [{"message": {"content": "ok"}}]}
        with patch.object(agent_service, "get_active_tool_definitions", return_value=definitions) as get_defs, \
                patch.object(agent_service, "chat_completion", return_value=response) as complete:
            result = agent_service._call_deepseek([{"role": "user", "content": "x"}])

        self.assertIs(result, response)
        get_defs.assert_called_once_with()
        self.assertIs(complete.call_args.kwargs["tools"], definitions)

    def test_streaming_decision_uses_current_active_definitions(self):
        definitions = [{"type": "function", "function": {"name": "active_custom"}}]
        response = {"choices": [{"message": {"content": "ok"}}]}
        with patch.object(chat_stream, "is_deepseek_configured", return_value=True), \
                patch.object(chat_stream, "get_active_tool_definitions", return_value=definitions) as get_defs, \
                patch.object(chat_stream, "chat_completion", return_value=response) as complete:
            result = chat_stream._call_deepseek_with_tools([{"role": "user", "content": "x"}])

        self.assertIs(result, response)
        get_defs.assert_called_once_with()
        self.assertIs(complete.call_args.kwargs["tools"], definitions)

    def test_planner_description_uses_active_schemas(self):
        schemas = [{"action": "active_custom", "description": "active", "params": {"x": "(string) value"}}]
        with patch("app.services.tools.lifecycle.get_active_planner_schemas", return_value=schemas) as get_schemas:
            description = planner_service._build_tools_description()

        get_schemas.assert_called_once_with()
        self.assertIn("active_custom", description)
        self.assertIn("(string) value", description)


if __name__ == "__main__":
    unittest.main()
