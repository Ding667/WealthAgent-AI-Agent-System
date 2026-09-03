import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services import agent_service
from app.tasks import async_tasks


class AgentSystemLogTests(unittest.TestCase):
    def test_agent_completed_propagates_context(self):
        rag = {"memory_context": [], "knowledge_context": []}
        result = {"answer": "ok", "tool_calls": [], "usage": {"total_tokens": 4}}
        with patch.object(agent_service, "build_context", return_value=rag) as build, \
             patch.object(agent_service, "_agent_loop_core", return_value=result), \
             patch.object(agent_service, "record_system_log") as write_log:
            output = agent_service.agent_loop_with_rag(
                user_id=7, query="query", trace_id=11, request_id="req-1",
                session_id=13, tenant_id=17,
            )

        self.assertEqual(output, result)
        self.assertEqual(build.call_args.kwargs["request_id"], "req-1")
        self.assertEqual(build.call_args.kwargs["trace_id"], 11)
        self.assertEqual(
            [call.kwargs["event_code"] for call in write_log.call_args_list],
            ["agent.request.started", "agent.request.completed"],
        )
        self.assertEqual(write_log.call_args_list[1].kwargs["request_id"], "req-1")

    def test_agent_failure_and_timeout_are_recorded(self):
        cases = [(RuntimeError("down"), "agent.request.failed"),
                 (TimeoutError("slow"), "agent.request.timeout")]
        for error, event_code in cases:
            with self.subTest(event_code=event_code), \
                 patch.object(agent_service, "build_context", return_value={"memory_context": [], "knowledge_context": []}), \
                 patch.object(agent_service, "_agent_loop_core", side_effect=error), \
                 patch.object(agent_service, "record_system_log") as write_log:
                with self.assertRaises(type(error)):
                    agent_service.agent_loop_with_rag(user_id=7, query="query")
            self.assertEqual(write_log.call_args_list[0].kwargs["event_code"], "agent.request.started")
            self.assertEqual(write_log.call_args_list[-1].kwargs["event_code"], event_code)


class _FakeQuery:
    def __init__(self, task):
        self.task = task

    def filter(self, *args):
        return self

    def first(self):
        return self.task


class _FakeSession:
    def __init__(self, task):
        self.task = task
        self.commits = 0

    def query(self, model):
        return _FakeQuery(self.task)

    def commit(self):
        self.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


class TaskSystemLogTests(unittest.TestCase):
    def test_only_real_status_changes_are_logged(self):
        task = SimpleNamespace(id=3, user_id=7, task_type="chat", status="pending",
                               updated_at=None, output_data=None, error=None,
                               progress=0, completed_at=None)
        db = _FakeSession(task)
        with patch.object(async_tasks, "SessionLocal", return_value=db), \
             patch.object(async_tasks, "record_system_log") as write_log:
            async_tasks._update_task_status(3, "running", progress=10)
            async_tasks._update_task_status(3, "running", progress=30)
            async_tasks._update_task_status(3, "success", progress=100)

        self.assertEqual(
            [call.kwargs["event_code"] for call in write_log.call_args_list],
            ["task.started", "task.completed"],
        )
        self.assertEqual(write_log.call_args_list[0].kwargs["resource_id"], 3)
        self.assertFalse(write_log.call_args_list[0].kwargs["commit"])


if __name__ == "__main__":
    unittest.main()
