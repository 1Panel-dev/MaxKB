import json
import uuid
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from application.workflow.message.struct.content import NodeInfo, Position
from application.workflow.message.struct.text_content import TextContent
from application.workflow.message.struct.usage_content import UsageContent
from application.workflow.message_queue import InMemoryMessageQueue
from application.workflow.status import Status
from chat.serializers import chat as chat_module

LOCMEM_CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


def text(content_id, content, status=Status.RUNNING):
    return TextContent(content_id, content, status, NodeInfo("n1", "AI", Status.RUNNING), Position("n1")).to_dict()


@override_settings(CACHES=LOCMEM_CACHE)
class InterruptChatRecordTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.mq = InMemoryMessageQueue()
        mq_patch = patch.object(chat_module, "get_message_queue", return_value=self.mq)
        mq_patch.start()
        self.addCleanup(mq_patch.stop)
        self.chat_record = MagicMock(messages=[])
        queryset = MagicMock()
        queryset.return_value.filter.return_value.only.return_value.first.return_value = self.chat_record
        qs_patch = patch.object(chat_module, "QuerySet", queryset)
        qs_patch.start()
        self.addCleanup(qs_patch.stop)
        history_patch = patch.object(chat_module, "ChatHistory")
        self.history = history_patch.start()
        self.addCleanup(history_patch.stop)
        self.record_id = str(uuid.uuid4())

    def interrupt(self):
        return chat_module.interrupt_chat_record(self.record_id)

    def test_interrupt_ends_queue(self):
        self.mq.produce(self.record_id, text("t1", "partial"))
        self.assertTrue(self.interrupt())
        self.assertTrue(self.mq.is_done(self.record_id))
        queued = [json.loads(m["data"]) for m in self.mq.get_messages(self.record_id)]
        self.assertEqual([m["type"] for m in queued], ["TEXT", "FAILURE"])

    def test_streamed_answer_is_aggregated_into_record(self):
        self.mq.produce(self.record_id, text("t1", "Hel"))
        self.mq.produce(self.record_id, UsageContent("t1", {"input_tokens": 1}, None, None).to_dict())
        self.mq.produce(self.record_id, text("t1", "lo"))
        self.interrupt()
        messages = self.chat_record.messages
        self.assertEqual([m["type"] for m in messages], ["TEXT", "FAILURE"])
        self.assertEqual(messages[0]["content"], "Hello")
        self.chat_record.save.assert_called_once_with(update_fields=["messages"])
        self.history.return_value.append.assert_called_once_with(self.chat_record)

    def test_reads_queue_past_one_batch(self):
        with patch.object(chat_module, "_QUEUE_READ_BATCH", 2):
            for piece in "abcde":
                self.mq.produce(self.record_id, text("t1", piece))
            self.interrupt()
        self.assertEqual(self.chat_record.messages[0]["content"], "abcde")

    def test_saved_blocks_are_not_duplicated(self):
        # 进程在写库之后、写结束标记之前退出：库里和队列里是同一批块
        self.chat_record.messages = [text("t1", "Hello", Status.SUCCESS)]
        self.mq.produce(self.record_id, text("t1", "Hel"))
        self.mq.produce(self.record_id, text("t1", "lo", Status.SUCCESS))
        self.interrupt()
        self.assertEqual([m["type"] for m in self.chat_record.messages], ["TEXT", "FAILURE"])
        self.assertEqual(self.chat_record.messages[0]["content"], "Hello")

    def test_earlier_saved_blocks_keep_their_place(self):
        # 表单续跑：库里已有上一段的内容，本段新输出追加在后
        self.chat_record.messages = [text("old", "first part", Status.SUCCESS)]
        self.mq.produce(self.record_id, text("t2", "second"))
        self.interrupt()
        contents = [m.get("content") for m in self.chat_record.messages]
        self.assertEqual(contents[:2], ["first part", "second"])
        self.assertEqual(self.chat_record.messages[-1]["type"], "FAILURE")

    def test_unreadable_block_is_skipped(self):
        self.mq.produce(self.record_id, "not json")
        self.mq.produce(self.record_id, text("t1", "ok"))
        self.interrupt()
        self.assertEqual(self.chat_record.messages[0]["content"], "ok")

    def test_queue_read_failure_still_writes_interrupt(self):
        with patch.object(self.mq, "get_messages", side_effect=RuntimeError("redis down")):
            self.interrupt()
        self.assertEqual([m["type"] for m in self.chat_record.messages], ["FAILURE"])

    def test_concurrent_waiters_write_only_once(self):
        self.assertTrue(self.interrupt())
        self.assertFalse(self.interrupt())
        self.assertEqual(len(self.mq.get_messages(self.record_id)), 1)
        self.chat_record.save.assert_called_once()
