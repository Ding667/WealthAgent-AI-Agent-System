import unittest
from unittest.mock import patch

from app.security.prompt_guard import PromptGuard


class _FakeSession:
    def __init__(self):
        self.entry = None

    def add(self, entry):
        self.entry = entry

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class PromptGuardLogTests(unittest.TestCase):
    def test_security_log_content_is_redacted_before_persisting(self):
        db = _FakeSession()
        with patch("app.security.prompt_guard.SessionLocal", return_value=db):
            PromptGuard._log(
                7,
                "leak",
                "sensitive output",
                "password: secret123 phone 13800138000 token eyJabc.def.ghi",
                "REDACT",
                "medium",
            )

        self.assertIsNotNone(db.entry)
        self.assertNotIn("secret123", db.entry.content)
        self.assertNotIn("13800138000", db.entry.content)
        self.assertNotIn("eyJabc.def.ghi", db.entry.content)
        self.assertIn("[PASSWORD_REDACTED]", db.entry.content)


if __name__ == "__main__":
    unittest.main()
