import unittest
from types import SimpleNamespace

from app.services.system_log_service import get_request_context, record_system_log, sanitize_detail


class FakeSession:
    def __init__(self):
        self.added, self.flushed, self.committed, self.refreshed = [], False, False, False
    def add(self, entry): self.added.append(entry)
    def flush(self): self.flushed = True
    def commit(self): self.committed = True
    def refresh(self, entry): self.refreshed = True


class SystemLogServiceTests(unittest.TestCase):
    def test_sanitize_detail(self):
        result = sanitize_detail({"password": "secret", "nested": {"Authorization": "Bearer x"}, "token_count": 3, "text": "x" * 20}, max_string_length=10)
        self.assertEqual(result["password"], "[REDACTED]")
        self.assertEqual(result["nested"]["Authorization"], "[REDACTED]")
        self.assertEqual(result["token_count"], 3)
        self.assertTrue(result["text"].endswith("...[truncated]"))

    def test_record_reuses_existing_transaction(self):
        db = FakeSession()
        entry = record_system_log(category="ADMIN", event_code="admin.tool.deleted", message="deleted", detail={"api_key": "secret"}, db=db, commit=False, strict=True)
        self.assertEqual(len(db.added), 1)
        self.assertTrue(db.flushed)
        self.assertFalse(db.committed)
        self.assertEqual(entry.category, "admin")
        self.assertEqual(entry.detail["api_key"], "[REDACTED]")

    def test_request_context_omits_ip_by_default(self):
        request = SimpleNamespace(state=SimpleNamespace(request_id="req-1", user_id=7, current_user=SimpleNamespace(id=7, username="admin", tenant_id=3)), method="GET", url=SimpleNamespace(path="/api/admin/v2/logs"), headers={"user-agent": "test"}, client=SimpleNamespace(host="127.0.0.1"))
        context = get_request_context(request)
        self.assertEqual(context["http_path"], "/api/admin/v2/logs")
        self.assertNotIn("ip_address", context)


if __name__ == "__main__":
    unittest.main()
