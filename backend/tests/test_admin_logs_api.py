import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from app.api.routes import admin_v2
from app.db.models import SecurityLog, SystemLog, User


class _FakeQuery:
    def __init__(self, rows):
        self.rows = list(rows)

    def filter(self, *conditions):
        return self

    def order_by(self, *ordering):
        return self

    def limit(self, amount):
        self.rows = self.rows[:amount]
        return self

    def all(self):
        return list(self.rows)

    def count(self):
        return len(self.rows)

    def first(self):
        return self.rows[0] if self.rows else None


class _FakeDB:
    def __init__(self, system_rows, security_rows, users):
        self.rows = {
            SystemLog: system_rows,
            SecurityLog: security_rows,
            User: users,
        }

    def query(self, model):
        return _FakeQuery(self.rows.get(model, []))

    def close(self):
        pass


class AdminLogsApiTests(unittest.TestCase):
    def setUp(self):
        now = datetime.now()
        self.system = SimpleNamespace(
            id=1, occurred_at=now, created_at=now, category="tool",
            event_code="tool.call.completed", severity="info", status="success",
            message="Tool 执行成功", detail={"result_keys": ["value"]},
            actor_user_id=7, actor_username_snapshot=None, subject_user_id=None,
            resource_type="tool", resource_id="demo", request_id="req-1",
            trace_id="trace-1", session_id="session-1", http_method="POST",
            http_path="/api/chat", duration_ms=12, error_code=None,
        )
        self.security = SimpleNamespace(
            id=2, created_at=now - timedelta(seconds=1), user_id=7,
            risk_type="injection", risk_level="high", content="blocked",
            detail='{"rule": "prompt_guard"}', action="BLOCK",
        )
        self.user = SimpleNamespace(id=7, username="alice")
        self.admin = SimpleNamespace(id=99, username="root", tenant_id=None)

    def _call_kwargs(self):
        return {
            "page": 1, "page_size": 20, "days": 7, "log_type": "",
            "user_id": 0, "category": "", "event_code": "", "severity": "",
            "status": "", "actor_user_id": 0, "subject_user_id": 0,
            "resource_type": "", "resource_id": "", "request_id": "",
            "trace_id": "", "keyword": "", "date_from": None, "date_to": None,
            "admin": self.admin,
        }

    def test_list_merges_sources_and_uses_prefixed_ids(self):
        db = _FakeDB([self.system], [self.security], [self.user])
        with patch.object(admin_v2, "SessionLocal", return_value=db):
            response = admin_v2.v2_list_logs(**self._call_kwargs())
        data = response.data
        self.assertEqual(data["total"], 2)
        self.assertEqual({row["id"] for row in data["logs"]}, {"system:1", "security:2"})
        self.assertEqual({row["source"] for row in data["logs"]}, {"system", "security"})

    def test_detail_and_stats(self):
        db = _FakeDB([self.system], [self.security], [self.user])
        with patch.object(admin_v2, "SessionLocal", return_value=db):
            detail = admin_v2.v2_log_detail("security:2", self.admin)
            stats = admin_v2.v2_log_stats(
                days=7, log_type="", user_id=0, category="", event_code="",
                severity="", status="", actor_user_id=0, subject_user_id=0,
                resource_type="", resource_id="", request_id="", trace_id="",
                keyword="", date_from=None, date_to=None, admin=self.admin,
            )
        self.assertEqual(detail.data["id"], "security:2")
        self.assertEqual(detail.data["status"], "rejected")
        self.assertEqual(detail.data["detail"]["rule"], "prompt_guard")
        self.assertEqual(stats.data["by_category"], {"tool": 1, "security": 1})
        self.assertEqual(stats.data["by_status"], {"success": 1, "rejected": 1})


if __name__ == "__main__":
    unittest.main()
