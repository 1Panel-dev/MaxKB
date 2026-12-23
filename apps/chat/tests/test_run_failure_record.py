import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from application.workflow.message.struct.text_content import TextContent
from application.workflow.message_queue import InMemoryMessageQueue
from application.workflow.status import Status
from chat.serializers import chat as chat_module
from chat.tests.test_chat_valid_failure import DATA, read_frames
from common.handle.impl.response.system_to_response import SystemToResponse


class FakeWorkflowManage:
    """输出一段回答后以指定错误结束的工作流。"""

    error = None

    def __init__(self, workflow, parameters, workflow_type, call_back, get_start_node):
        self.call_back = call_back
        self.context = {}
        self.start_node = SimpleNamespace()
        self.start_time = 0
        self.signal = None

    def get_details(self, **kwargs):
        return []

    def run(self):
        self.call_back.on_next(self, TextContent("t1", "partial", Status.RUNNING, None, None))
        self.call_back.on_complete(self, self.error)


class RunFailureRecordTests(SimpleTestCase):
    def run_chat(self, error):
        """隔离 DB 与工作流执行，返回 (落库的 messages, 队列中的块, SSE 帧)。"""
        self.mq = InMemoryMessageQueue()
        names = [
            "resolve_chat_user",
            "resolve_chat_user_group",
            "ChatHistory",
            "get_work_flow",
            "new_instance",
            "ChatRecord",
            "QuerySet",
            "ChatCountSerializer",
            "identity_from_server",
            "enqueue_round_memory",
            "init_chat_variable",
            "WorkflowRunRegistry",
            "run_owner",
        ]
        for name in names:
            patcher = patch.object(chat_module, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        for patcher in (
            patch.object(chat_module, "root_context", return_value={}),
            patch.object(chat_module, "get_message_queue", return_value=self.mq),
            patch.object(chat_module, "WorkflowManage", type("Manage", (FakeWorkflowManage,), {"error": error})),
            patch.object(chat_module.ChatSerializers, "ensure_chat_row", return_value=SimpleNamespace(meta={})),
            patch.object(chat_module.ChatSerializers, "get_defaults_record", return_value={}),
            patch.object(chat_module.ChatSerializers, "update_chat_variable"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        with patch.object(chat_module.ChatSerializers, "update_chat_record") as update_chat_record:
            serializer = chat_module.ChatSerializers(data=DATA)
            serializer.is_valid(raise_exception=True)
            response = serializer.chat_work_flow(
                MagicMock(default_model_setting={}),
                {"message": {"content": "hi"}, "stream": True},
                SystemToResponse(),
            )
            frames = read_frames(response)
        _user_id, record_id, _context, messages, *_rest = update_chat_record.call_args.args
        queued = [json.loads(m["data"]) for m in self.mq.get_messages(record_id)]
        return messages, queued, frames

    def test_error_is_saved_with_partial_answer(self):
        messages, queued, frames = self.run_chat(RuntimeError("model unavailable"))
        self.assertEqual([m["type"] for m in messages], ["TEXT", "FAILURE"])
        self.assertEqual(messages[1]["content"], "model unavailable")
        # 队列与记录中是同一个块，续传和刷新看到的一致
        self.assertEqual(queued[-1], messages[1])
        self.assertIn("model unavailable", frames[-2])

    def test_success_has_no_failure_block(self):
        messages, _queued, _frames = self.run_chat(None)
        self.assertEqual([m["type"] for m in messages], ["TEXT"])
