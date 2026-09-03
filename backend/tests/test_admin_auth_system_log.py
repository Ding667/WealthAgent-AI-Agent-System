import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.api.routes import admin_v2, auth


def _request():
    return SimpleNamespace(
        state=SimpleNamespace(request_id="req-auth", current_user=None),
        method="POST",
        url=SimpleNamespace(path="/api/auth/login"),
        headers={"user-agent": "test"},
        client=SimpleNamespace(host="127.0.0.1"),
    )


class AdminAuthLogTests(unittest.TestCase):
    def test_auth_helper_carries_request_and_sanitizes_detail(self):
        with patch.object(auth, "record_system_log") as write_log:
            auth._record_auth_event(
                request=_request(), event_code="auth.login.failed",
                message="登录失败", status="failed", severity="warning",
                username="alice", detail={"reason": "invalid_password"},
            )
        call = write_log.call_args.kwargs
        self.assertEqual(call["category"], "auth")
        self.assertEqual(call["request_id"], "req-auth")
        self.assertEqual(call["actor_username_snapshot"], "alice")
        self.assertEqual(call["detail"]["reason"], "invalid_password")
        # The route helper must not pass a raw credential as a top-level field.
        self.assertNotIn("password", call)

    def test_admin_helper_records_actor_object_and_changed_fields(self):
        admin = SimpleNamespace(id=9, username="root", tenant_id=2)
        with patch.object(admin_v2, "record_system_log") as write_log:
            admin_v2._record_admin_event(
                admin=admin, event_code="admin.user.updated",
                message="用户信息已更新", subject_user_id=17,
                resource_type="user", resource_id=17,
                detail={"fields": ["username", "password"]},
            )
        call = write_log.call_args.kwargs
        self.assertEqual(call["category"], "admin")
        self.assertEqual(call["actor_user_id"], 9)
        self.assertEqual(call["subject_user_id"], 17)
        self.assertEqual(call["resource_id"], 17)
        self.assertEqual(call["detail"]["fields"], ["username", "password"])
        self.assertNotIn("secret", str(call))


if __name__ == "__main__":
    unittest.main()
