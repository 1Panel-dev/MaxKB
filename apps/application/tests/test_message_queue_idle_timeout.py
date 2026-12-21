import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from application.workflow import message_queue
from application.workflow.message_queue import InMemoryMessageQueue, RedisStreamMessageQueue


class FakeClock:
    """每次 XREAD 推进固定时长，模拟慢节点之间的间隔。"""

    def __init__(self, step):
        self.now = 0
        self.step = step

    def monotonic(self):
        return self.now

    def advance(self):
        self.now += self.step


class FakeRedis:
    def __init__(self, clock, batches, done=False):
        self.clock = clock
        self.batches = list(batches)
        self.done = done

    def xread(self, streams, count=None, block=None):
        if block is None:  # 读到 done 后的非阻塞收尾读
            return None
        self.clock.advance()
        if not self.batches:
            return None
        msg_id = self.batches.pop(0)
        return [(b"mq:record", [(msg_id.encode(), {b"data": msg_id.encode()})])]

    def exists(self, key):
        return int(self.done and key.endswith(":done"))


def consume_with_clock(redis, clock, timeout):
    received, on_done = [], Mock()
    fake_time = SimpleNamespace(monotonic=clock.monotonic, sleep=time.sleep, time=time.time)
    with patch.object(message_queue, "time", fake_time):
        RedisStreamMessageQueue(redis_client=redis).consume(
            "record", on_message=lambda mid, _: received.append(mid), on_done=on_done, timeout=timeout
        )
    return received, on_done


class RedisConsumeIdleTimeoutTests(SimpleTestCase):
    def test_messages_keep_consume_alive_beyond_the_timeout(self):
        clock = FakeClock(step=100)
        redis = FakeRedis(clock, ["1-0", "2-0", "3-0"], done=True)
        received, on_done = consume_with_clock(redis, clock, timeout=150)
        self.assertEqual(received, ["1-0", "2-0", "3-0"])
        self.assertGreater(clock.now, 150)
        on_done.assert_called_once()

    def test_silence_longer_than_the_timeout_ends_consume(self):
        clock = FakeClock(step=100)
        received, on_done = consume_with_clock(FakeRedis(clock, []), clock, timeout=250)
        self.assertEqual(received, [])
        self.assertEqual(clock.now, 300)
        on_done.assert_called_once()


class InMemoryConsumeIdleTimeoutTests(SimpleTestCase):
    def test_messages_keep_consume_alive_beyond_the_timeout(self):
        mq = InMemoryMessageQueue()

        def produce():
            for i in range(8):
                mq.produce("record", f"m{i}")
                time.sleep(0.05)
            mq.produce_done("record")

        producer = threading.Thread(target=produce)
        received = []
        started = time.monotonic()
        producer.start()
        mq.consume("record", on_message=lambda _, data: received.append(data), timeout=0.3)
        producer.join()
        self.assertEqual(received, [f"m{i}" for i in range(8)])
        self.assertGreater(time.monotonic() - started, 0.3)

    def test_silence_longer_than_the_timeout_ends_consume(self):
        on_done = Mock()
        started = time.monotonic()
        InMemoryMessageQueue().consume("record", on_done=on_done, timeout=0.1)
        self.assertLess(time.monotonic() - started, 1)
        on_done.assert_called_once()
