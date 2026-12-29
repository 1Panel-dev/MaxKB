"""await_complete_or_cancel must not leak a blocked thread per call."""

import threading
import time

from django.test import SimpleTestCase

from common.utils.thread_pool import await_complete_or_cancel


def _live_thread_count():
    return len([t for t in threading.enumerate() if t.is_alive()])


class AwaitCompleteOrCancelTests(SimpleTestCase):
    def test_done_first_returns_false_without_calling_on_cancel(self):
        done, cancel = threading.Event(), threading.Event()
        done.set()
        calls = []
        self.assertFalse(await_complete_or_cancel(done, cancel, lambda: calls.append(1)))
        self.assertEqual(calls, [])

    def test_cancel_first_returns_true_and_calls_on_cancel_once(self):
        done, cancel = threading.Event(), threading.Event()
        cancel.set()
        calls = []
        self.assertTrue(await_complete_or_cancel(done, cancel, lambda: calls.append(1)))
        self.assertEqual(calls, [1])

    def test_cancel_wins_when_both_already_set(self):
        done, cancel = threading.Event(), threading.Event()
        done.set()
        cancel.set()
        self.assertTrue(await_complete_or_cancel(done, cancel, lambda: None))

    def test_waits_until_done_is_set(self):
        done, cancel = threading.Event(), threading.Event()
        threading.Timer(0.1, done.set).start()
        start = time.monotonic()
        self.assertFalse(await_complete_or_cancel(done, cancel, lambda: None))
        self.assertGreaterEqual(time.monotonic() - start, 0.1)

    def test_waits_until_cancel_is_set(self):
        done, cancel = threading.Event(), threading.Event()
        threading.Timer(0.1, cancel.set).start()
        start = time.monotonic()
        self.assertTrue(await_complete_or_cancel(done, cancel, lambda: None))
        self.assertGreaterEqual(time.monotonic() - start, 0.1)

    def test_repeated_calls_do_not_leak_threads(self):
        # Warm up once so one-off interpreter threads are already counted.
        done, cancel = threading.Event(), threading.Event()
        done.set()
        await_complete_or_cancel(done, cancel, lambda: None)
        time.sleep(0.05)
        before = _live_thread_count()
        for _ in range(20):
            done, cancel = threading.Event(), threading.Event()
            done.set()
            self.assertFalse(await_complete_or_cancel(done, cancel, lambda: None))
        for _ in range(20):
            done, cancel = threading.Event(), threading.Event()
            cancel.set()
            self.assertTrue(await_complete_or_cancel(done, cancel, lambda: None))
        time.sleep(0.05)
        self.assertLessEqual(_live_thread_count(), before)
