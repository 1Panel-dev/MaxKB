from types import SimpleNamespace

from django.test import SimpleTestCase

from common.cache.mem_cache import MemCache


class MemCacheClearTimeoutDataTests(SimpleTestCase):
    def setUp(self):
        self.cache = MemCache(self.id(), {})

    def test_clear_timeout_data_removes_expired_and_keeps_live(self):
        # timeout=-1 puts the expiry in the past, so the entry is expired
        # on the next get(); clear_timeout_data must not raise
        # "dictionary changed size during iteration".
        self.cache.set("expired-1", 1, timeout=-1)
        self.cache.set("live", 2, timeout=3600)
        self.cache.set("expired-2", 3, timeout=-1)

        self.cache.clear_timeout_data()

        self.assertIsNone(self.cache.get("expired-1"))
        self.assertIsNone(self.cache.get("expired-2"))
        self.assertEqual(self.cache.get("live"), 2)

    def test_clear_by_application_id_only_removes_matching(self):
        mine = SimpleNamespace(application=SimpleNamespace(id="app-1"))
        other = SimpleNamespace(application=SimpleNamespace(id="app-2"))
        self.cache.set("mine", mine, timeout=3600)
        self.cache.set("other", other, timeout=3600)
        self.cache.set("plain", 1, timeout=3600)

        self.cache.clear_by_application_id("app-1")

        self.assertIsNone(self.cache.get("mine"))
        self.assertIs(self.cache.get("other"), other)
        self.assertEqual(self.cache.get("plain"), 1)
