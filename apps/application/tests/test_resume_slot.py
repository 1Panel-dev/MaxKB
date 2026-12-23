import uuid
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from application.workflow import resume_slot
from application.workflow.resume_slot import ResumeSlot
from chat.serializers.chat import ResumeSerializers


class ResumeSlotTests(SimpleTestCase):
    """名额读写跑在真实 Redis 上，过期与 Lua 逻辑无法靠 mock 验证；连不上 Redis 时跳过。"""

    def setUp(self):
        try:
            self.redis = resume_slot._redis()
            self.redis.ping()
        except Exception as e:
            self.skipTest(f"Redis unavailable: {e}")
        self.namespace = f"test-resume-{uuid.uuid4().hex}"
        self.enterContext(patch.object(resume_slot, "CHECK_INTERVAL", 0))
        self.addCleanup(self.cleanup)

    def cleanup(self):
        keys = list(self.redis.scan_iter(match=f"{self.namespace}:*"))
        if keys:
            self.redis.delete(*keys)

    def slot(self, record_id="record"):
        slot = ResumeSlot(record_id, namespace=self.namespace, redis=self.redis)
        slot.acquire()
        return slot

    def test_only_the_latest_resume_of_a_record_is_kept(self):
        slots = [self.slot() for _ in range(4)]
        self.assertEqual([s.check_evicted() for s in slots], [True, True, True, False])

    def test_resumes_of_different_records_do_not_affect_each_other(self):
        slots = [self.slot(record_id=str(i)) for i in range(5)]
        self.assertEqual([s.check_evicted() for s in slots], [False] * 5)

    def test_releasing_an_evicted_resume_keeps_the_new_holder(self):
        old, new = self.slot(), self.slot()
        old.release()
        self.assertFalse(new.check_evicted())
        latest = self.slot()
        self.assertTrue(new.check_evicted())
        self.assertFalse(latest.check_evicted())

    def test_release_removes_the_key(self):
        slot = self.slot()
        slot.release()
        self.assertEqual(list(self.redis.scan_iter(match=f"{self.namespace}:*")), [])

    def test_long_resume_extends_its_expiration(self):
        slot = self.slot()
        key = f"{self.namespace}:record:record"
        self.redis.expire(key, 10)
        slot._next_refresh = 0
        self.assertFalse(slot.check_evicted())
        self.assertGreater(self.redis.ttl(key), 10)


class ResumeSlotFailOpenTests(SimpleTestCase):
    def test_redis_errors_never_stop_the_resume(self):
        redis = Mock()
        redis.set.side_effect = redis.get.side_effect = redis.eval.side_effect = ConnectionError("redis down")
        slot = ResumeSlot("record", redis=redis)
        with patch.object(resume_slot, "CHECK_INTERVAL", 0):
            slot.acquire()
            self.assertFalse(slot.check_evicted())
            slot.release()


class EvictedResumeStreamTests(SimpleTestCase):
    def test_evicted_resume_reports_replaced_without_done(self):
        slot = Mock(evicted=True)
        slot.check_evicted.return_value = True

        def consume(**kwargs):
            self.assertTrue(kwargs["should_stop"]())
            kwargs["on_done"]()

        stream = ResumeSerializers()._stream_from_queue(SimpleNamespace(consume=consume), "record", "0", slot)
        self.assertEqual(list(stream), ['data: {"type": "REPLACED"}\n\n'])
        slot.acquire.assert_called_once()
        slot.release.assert_called_once()

    def test_finished_resume_only_sends_done(self):
        slot = Mock(evicted=False)
        slot.check_evicted.return_value = False

        def consume(**kwargs):
            kwargs["on_done"]()

        stream = ResumeSerializers()._stream_from_queue(SimpleNamespace(consume=consume), "record", "0", slot)
        self.assertEqual(list(stream), ["data: [DONE]\n\n"])
        slot.release.assert_called_once()
