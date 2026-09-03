import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app.api.routes import admin_v2


class _DB:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0
        self.closed = 0

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed += 1


class AdminToolLifecycleApiTests(unittest.TestCase):
    def setUp(self):
        self.admin = SimpleNamespace(id=7, username="root", tenant_id=1)

    def test_list_uses_lifecycle_metadata(self):
        metadata = [{"name": "demo_custom", "status": "active", "builtin": False}]
        with patch.object(admin_v2, "list_tool_metadata", return_value=metadata) as listing:
            response = admin_v2.v2_list_tools(self.admin)
        listing.assert_called_once_with()
        self.assertEqual(response.data["tools"], metadata)
        self.assertEqual(response.data["total"], 1)

    def test_create_records_admin_event_and_commits(self):
        db = _DB()
        result = {
            "name": "demo_custom", "display_name": "演示工具", "params": [{"name": "x"}],
            "tags": ["测试"], "webhook_configured": False, "builtin": False,
        }
        with patch.object(admin_v2, "SessionLocal", return_value=db), \
                patch.object(admin_v2, "create_custom_tool", return_value=result) as create, \
                patch.object(admin_v2, "_record_admin_event") as record:
            response = admin_v2.v2_create_tool({"name": "demo_custom"}, self.admin)

        create.assert_called_once_with({"name": "demo_custom"}, updated_by=7, db=db)
        self.assertEqual(record.call_args.kwargs["event_code"], "admin.tool.created")
        self.assertEqual(record.call_args.kwargs["resource_id"], "demo_custom")
        self.assertEqual(db.commits, 1)
        self.assertEqual(response.data, result)

    def test_markdown_upload_records_source_without_webhook_value(self):
        db = _DB()
        result = {
            "name": "markdown_tool", "display_name": "Markdown Tool", "params": [],
            "tags": [], "webhook_configured": True, "builtin": False,
        }
        upload = SimpleNamespace(file=io.BytesIO(b"---\nname: markdown_tool\n---\nbody"), filename="tool.md")
        with patch.object(admin_v2, "SessionLocal", return_value=db), \
                patch.object(admin_v2, "create_tool_from_markdown", return_value=result) as create, \
                patch.object(admin_v2, "_record_admin_event") as record:
            response = admin_v2.v2_upload_tool(upload, self.admin)

        create.assert_called_once()
        self.assertEqual(create.call_args.kwargs["updated_by"], 7)
        self.assertEqual(record.call_args.kwargs["event_code"], "admin.tool.created")
        self.assertEqual(record.call_args.kwargs["detail"]["source"], "markdown")
        self.assertNotIn("webhook_url", str(record.call_args.kwargs["detail"]))
        self.assertEqual(db.commits, 1)
        self.assertEqual(response.data, result)

    def test_update_status_and_delete_write_events(self):
        db = _DB()
        updated = {"name": "demo_custom", "status": "disabled", "builtin": False}
        with patch.object(admin_v2, "SessionLocal", return_value=db), \
                patch.object(admin_v2, "get_tool_state", return_value={
                    "exists": True, "builtin": False, "status": "active",
                }), \
                patch.object(admin_v2, "update_custom_tool", return_value=updated), \
                patch.object(admin_v2, "_record_admin_event") as record:
            response = admin_v2.v2_update_tool("demo_custom", {"status": "disabled"}, self.admin)

        self.assertEqual(response.data, updated)
        self.assertEqual(record.call_args.kwargs["event_code"], "admin.tool.status_changed")
        self.assertEqual(db.commits, 1)

        db = _DB()
        deleted = {"name": "demo_custom", "status": "deleted", "builtin": False}
        with patch.object(admin_v2, "SessionLocal", return_value=db), \
                patch.object(admin_v2, "get_tool_state", return_value={
                    "exists": True, "builtin": False, "status": "active",
                }), \
                patch.object(admin_v2, "delete_tool", return_value=deleted), \
                patch.object(admin_v2, "_record_admin_event") as record:
            response = admin_v2.v2_delete_tool("demo_custom", self.admin)

        self.assertTrue(response.data["deleted"])
        self.assertEqual(record.call_args.kwargs["event_code"], "admin.tool.deleted")
        self.assertEqual(db.commits, 1)

    def test_unknown_tool_returns_not_found_without_delete(self):
        db = _DB()
        with patch.object(admin_v2, "SessionLocal", return_value=db), \
                patch.object(admin_v2, "get_tool_state", return_value={
                    "exists": False, "builtin": False, "status": "deleted",
                }), \
                patch.object(admin_v2, "delete_tool") as delete:
            with self.assertRaises(HTTPException) as raised:
                admin_v2.v2_delete_tool("missing", self.admin)

        self.assertEqual(raised.exception.status_code, 404)
        delete.assert_not_called()
        self.assertEqual(db.rollbacks, 1)


if __name__ == "__main__":
    unittest.main()
