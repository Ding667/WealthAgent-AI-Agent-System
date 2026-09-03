import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.middleware.request_log import RequestLogMiddleware


class _Response:
    def __init__(self, status_code):
        self.status_code = status_code
        self.headers = {}


class RequestLogMiddlewareTests(unittest.TestCase):
    def _request(self, path):
        return SimpleNamespace(
            state=SimpleNamespace(), method="GET",
            url=SimpleNamespace(path=path), headers={"user-agent": "test"},
        )

    def test_admin_denied_is_persisted(self):
        request = self._request("/api/admin/v2/logs")

        async def call_next(_request):
            return _Response(403)

        middleware = object.__new__(RequestLogMiddleware)
        with patch("app.middleware.request_log.record_system_log") as write_log:
            response = asyncio.run(middleware.dispatch(request, call_next))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(write_log.call_args.kwargs["event_code"], "http.request.denied")
        self.assertEqual(write_log.call_args.kwargs["status"], "rejected")

    def test_successful_health_request_is_not_persisted(self):
        request = self._request("/api/health")

        async def call_next(_request):
            return _Response(200)

        middleware = object.__new__(RequestLogMiddleware)
        with patch("app.middleware.request_log.record_system_log") as write_log:
            asyncio.run(middleware.dispatch(request, call_next))
        write_log.assert_not_called()


if __name__ == "__main__":
    unittest.main()
