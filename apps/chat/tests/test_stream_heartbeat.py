import json
import queue
import threading
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from django.test import SimpleTestCase

from chat.serializers import chat
from common.handle.impl.response.openai_to_response import OpenaiToResponse


class StreamHeartbeatTests(SimpleTestCase):
    def test_silence_emits_comments_until_the_original_event_arrives(self):
        source = Mock()
        event = ("chunk", {"content": "answer"})
        source.get.side_effect = [queue.Empty, queue.Empty, event]
        with patch.object(chat, "time") as clock:
            clock.monotonic.side_effect = [0, 15, 15, 30, 30]
            stream = chat._wait_for_stream_item(source)
            self.assertEqual(next(stream), ": ping\n\n")
            self.assertEqual(next(stream), ": ping\n\n")
            with self.assertRaises(StopIteration) as stop:
                next(stream)
        self.assertIs(stop.exception.value, event)
        self.assertEqual(source.get.call_args_list, [call(timeout=15)] * 3)

    def test_filtered_progress_does_not_postpone_a_heartbeat(self):
        source = queue.Queue()
        for block in ({"type": "FORM"}, {"type": "FORM"}, {"type": "TEXT", "content": "answer"}):
            source.put(("chunk", block))
        source.put(("done", None))
        serializer = chat.ChatSerializers(
            instance={"chat_id": "chat", "chat_user_id": "user", "chat_user_type": "CHAT_USER", "application_id": None}
        )
        with (
            patch.object(chat, "resolve_chat_user"),
            patch.object(chat, "resolve_chat_user_group"),
            patch.object(chat, "ChatHistory"),
            patch.object(chat, "new_instance"),
            patch.object(serializer, "ensure_chat_row"),
            patch.object(chat, "WorkflowManage") as workflow,
            patch.object(chat, "WorkflowRunRegistry"),
            patch.object(chat, "run_owner"),
            patch.object(chat, "init_chat_variable"),
            patch.object(chat, "queue", Queue=lambda: source, Empty=queue.Empty),
            patch.object(chat, "time") as clock,
        ):
            workflow.return_value.get_details.return_value = [{"answer_tokens": 3}]
            clock.monotonic.side_effect = [0, 10, 15, 15, 16]
            response = serializer.chat_work_flow(
                Mock(type="WORK_FLOW"), {"stream": True, "chat_record_id": "record"}, OpenaiToResponse()
            )
            self.assertEqual(response["X-Accel-Buffering"], "no")
            ping, content, end, done = response.streaming_content
        self.assertEqual(ping, b": ping\n\n")
        self.assertEqual(json.loads(content.removeprefix(b"data: "))["choices"][0]["delta"]["content"], "answer")
        self.assertEqual(json.loads(end.removeprefix(b"data: "))["usage"]["completion_tokens"], 3)
        self.assertEqual(done, b"data: [DONE]\n\n")

    def test_heartbeat_does_not_restart_the_resume_timeout(self):
        source = Mock()
        source.get.side_effect = queue.Empty
        with patch.object(chat, "time") as clock:
            clock.monotonic.side_effect = [0, 15, 15, 20]
            stream = chat._wait_for_stream_item(source, idle_timeout=20)
            self.assertEqual(next(stream), ": ping\n\n")
            with self.assertRaises(queue.Empty):
                next(stream)
        self.assertEqual(source.get.call_args_list, [call(timeout=15), call(timeout=5)])

    def test_resume_preserves_event_ids_and_completion_after_silence(self):
        ready = threading.Event()

        def consume(**kwargs):
            ready.wait(2)
            kwargs["on_message"]("8-1", "answer")
            kwargs["on_done"]()

        stream = chat.ResumeSerializers()._stream_from_queue(SimpleNamespace(consume=consume), "record", "7-1")
        with patch.object(chat, "_SSE_HEARTBEAT_SECONDS", 0.01):
            self.assertEqual(next(stream), ": ping\n\n")
        ready.set()
        self.assertEqual(list(stream), ["id: 8-1\ndata: answer\n\n", "data: [DONE]\n\n"])
