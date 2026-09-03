import unittest
from types import SimpleNamespace

from app.db.models import CustomToolConfig, ToolStatusOverride
from app.services.tools import lifecycle


class _Query:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, *conditions):
        return self

    def order_by(self, *ordering):
        return self

    def first(self):
        return self.rows[0] if self.rows else None

    def all(self):
        return list(self.rows)


class _DB:
    def __init__(self):
        self.custom = []
        self.overrides = []

    def query(self, model):
        return _Query(self.custom if model is CustomToolConfig else self.overrides)

    def add(self, value):
        if isinstance(value, CustomToolConfig):
            self.custom.append(value)
        else:
            self.overrides.append(value)

    def flush(self):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class ToolLifecycleTests(unittest.TestCase):
    def test_create_update_and_logical_delete_custom_tool(self):
        db = _DB()
        initial_count = len(lifecycle.list_tool_metadata(db=db))
        payload = {
            "name": "demo_custom", "display_name": "演示工具",
            "description": "用于测试的自定义工具", "tags": ["测试"],
            "parameters": [{"name": "code", "type": "string", "description": "代码", "required": True}],
        }
        created = lifecycle.create_custom_tool(payload, db=db)
        self.assertEqual(created["name"], "demo_custom")
        self.assertFalse(created["builtin"])
        self.assertEqual(len(lifecycle.list_tool_metadata(db=db)), initial_count + 1)
        updated = lifecycle.update_custom_tool("demo_custom", {"status": "disabled"}, db=db)
        self.assertEqual(updated["status"], "disabled")
        self.assertIsNone(lifecycle.resolve_active_tool("demo_custom", db=db))
        deleted = lifecycle.delete_tool("demo_custom", db=db)
        self.assertEqual(deleted["status"], "deleted")
        self.assertFalse([x for x in lifecycle.list_tool_metadata(db=db) if x["name"] == "demo_custom"])
        self.assertEqual(len(lifecycle.list_tool_metadata(db=db)), initial_count)

    def test_builtin_delete_is_an_override_and_can_be_seen_in_listing(self):
        db = _DB()
        name = lifecycle._tool_manager().list_names()[0]
        result = lifecycle.delete_tool(name, deleted_by=9, db=db)
        self.assertTrue(result["builtin"])
        self.assertEqual(result["status"], "deleted")
        self.assertNotIn(name, {item["name"] for item in lifecycle.list_tool_metadata(db=db)})
        self.assertEqual(
            lifecycle.list_tool_metadata(include_deleted=True, db=db)[0]["status"], "deleted"
        )

    def test_markdown_parser_and_invalid_name(self):
        metadata = lifecycle.parse_tool_markdown(
            "---\nname: markdown_tool\ndisplay_name: Markdown\ntags: one, two\n"
            "parameters:\n  - name: amount\n    type: number\n    required: true\n---\nbody"
        )
        self.assertEqual(metadata["tags"], ["one", "two"])
        self.assertEqual(metadata["parameters"][0]["type"], "number")
        with self.assertRaises(ValueError):
            lifecycle.create_custom_tool({"name": "bad-name", "display_name": "x", "description": "y"}, db=_DB())

    def test_inactive_custom_tool_returns_unavailable(self):
        config = CustomToolConfig(name="inactive_tool", display_name="Inactive",
                                  description="x", parameters=[], tags=[], status="disabled")
        tool = lifecycle.CustomWebhookTool(config)
        result = tool.execute()
        self.assertEqual(result["error_code"], "TOOL_UNAVAILABLE")

    def test_active_definitions_exclude_disabled_and_deleted_tools(self):
        db = _DB()
        builtin_name = lifecycle._tool_manager().list_names()[0]
        db.add(CustomToolConfig(
            name="active_custom", display_name="Active", description="active",
            parameters=[{"name": "value", "type": "string", "description": "value", "required": True}],
            tags=[], status="active",
        ))
        db.add(CustomToolConfig(
            name="disabled_custom", display_name="Disabled", description="disabled",
            parameters=[], tags=[], status="disabled",
        ))
        db.add(ToolStatusOverride(tool_name=builtin_name, status="deleted"))

        definitions = lifecycle.get_active_tool_definitions(db=db)
        names = {item["function"]["name"] for item in definitions}
        self.assertIn("active_custom", names)
        self.assertNotIn("disabled_custom", names)
        self.assertNotIn(builtin_name, names)
        custom_schema = next(item for item in definitions if item["function"]["name"] == "active_custom")
        self.assertEqual(custom_schema["function"]["parameters"]["required"], ["value"])

        planner_names = {item["action"] for item in lifecycle.get_active_planner_schemas(db=db)}
        self.assertIn("active_custom", planner_names)
        self.assertNotIn("disabled_custom", planner_names)

    def test_custom_serialisation_keeps_params_compatibility_field(self):
        config = CustomToolConfig(
            name="compat_tool", display_name="Compat", description="compat",
            parameters=[{"name": "x", "type": "integer", "description": "x", "required": False}],
            tags=[], status="active",
        )
        result = lifecycle._serialise_custom(config)
        self.assertEqual(result["parameters"], result["params"])
        self.assertEqual(result["params"][0]["name"], "x")


if __name__ == "__main__":
    unittest.main()
