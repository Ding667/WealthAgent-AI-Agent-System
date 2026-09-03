import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services import rag_service


class RagSystemLogTests(unittest.TestCase):
    def test_rag_success_and_failure_events(self):
        chunk = {"score": 0.9, "content": "secret text"}
        with patch.object(rag_service, "get_memories", return_value=[SimpleNamespace(memory_type="x", content="private")]), patch.object(rag_service, "similarity_search", return_value=[chunk]), patch.object(rag_service, "rerank_by_diversity", return_value=[chunk]), patch.object(rag_service, "record_system_log") as write_log:
            result = rag_service.build_context(7, "query", request_id="r")
        self.assertEqual(len(result["knowledge_context"]), 1)
        self.assertEqual(write_log.call_args.kwargs["event_code"], "rag.search.completed")
        self.assertNotIn("secret text", str(write_log.call_args.kwargs["detail"]))

        with patch.object(rag_service, "get_memories", side_effect=RuntimeError("down")), patch.object(rag_service, "record_system_log") as failed_log:
            with self.assertRaises(RuntimeError): rag_service.build_context(7, "query")
        self.assertEqual(failed_log.call_args.kwargs["event_code"], "rag.search.failed")


if __name__ == "__main__":
    unittest.main()
