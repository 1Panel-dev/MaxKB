from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from django.apps import apps
from django.core.cache.backends.locmem import LocMemCache
from django.db import connections, transaction
from django.test import SimpleTestCase, TransactionTestCase

from common import event
from common.constants.cache_version import Cache_Version
from common.utils import rsa_util


class RSAKeyCacheTests(SimpleTestCase):
    def setUp(self):
        self.cache = LocMemCache(self.id(), {})
        self.addCleanup(self.cache.clear)
        self.enterContext(patch.object(rsa_util, "rsa_cache", self.cache))
        self.load = self.enterContext(patch.object(rsa_util, "get_key_pair_by_sql"))
        self.db = self.enterContext(patch.object(rsa_util, "connection", in_atomic_block=False))
        self.db.settings_dict = {"HOST": "db", "PORT": 5432, "NAME": "primary", "AUTOCOMMIT": True}
        self.db.get_autocommit.return_value = True
        self.key = rsa_util.key_pair_cache_key()
        self.version = Cache_Version.SYSTEM.get_version()

    def test_read_and_invalidate_the_same_system_entry(self):
        self.cache.set(self.key, {"generation": "other-version"})
        self.load.side_effect = [{"generation": 1}, {"generation": 2}]
        self.assertEqual(rsa_util.get_key_pair(), {"generation": 1})
        self.assertEqual(rsa_util.get_key_pair(), {"generation": 1})
        self.load.assert_called_once_with()

        self.cache.delete(self.key, version=self.version)
        self.assertEqual(rsa_util.get_key_pair(), {"generation": 2})
        self.assertEqual(self.load.call_count, 2)

    def test_waiter_rechecks_the_system_entry_under_lock(self):
        self.load.side_effect = AssertionError("unexpected database read after another caller filled the cache")
        self.db.connection = None

        def fill_cache(blocking):
            self.assertTrue(blocking)
            self.cache.set(self.key, {"generation": 1}, version=self.version)
            return True

        with patch.object(rsa_util, "lock") as lock:
            lock.acquire.side_effect = fill_cache
            self.assertEqual(rsa_util.get_key_pair(), {"generation": 1})
            lock.release.assert_called_once_with()
        self.load.assert_not_called()

    def test_connection_holder_does_not_wait_for_lock_owner_to_acquire_a_connection(self):
        self.load.return_value = {"generation": "db"}
        with patch.object(rsa_util, "lock") as lock:
            lock.acquire.return_value = False
            self.assertEqual(rsa_util.get_key_pair(), self.load.return_value)
            lock.acquire.assert_called_once_with(blocking=False)
            lock.release.assert_not_called()
        self.load.assert_called_once_with()

    def test_shared_cache_is_scoped_to_the_database(self):
        self.cache.set("rsa_key", {"generation": "legacy"}, version=self.version)
        self.load.side_effect = [{"generation": 1}, {"generation": 2}]
        self.assertEqual(rsa_util.get_key_pair(), {"generation": 1})
        with patch.dict(self.db.settings_dict, NAME="other"):
            self.assertEqual(rsa_util.get_key_pair(), {"generation": 2})
        self.assertEqual(rsa_util.get_key_pair(), {"generation": 1})

    def test_uncommitted_key_is_not_shared(self):
        self.load.side_effect = [{"generation": "atomic"}, {"generation": "manual"}, {"generation": "committed"}]
        self.db.in_atomic_block = True
        self.assertEqual(rsa_util.get_key_pair(), {"generation": "atomic"})
        self.db.in_atomic_block = False
        self.db.get_autocommit.return_value = False
        self.assertEqual(rsa_util.get_key_pair(), {"generation": "manual"})
        self.assertIsNone(self.cache.get(self.key, version=self.version))
        self.db.get_autocommit.return_value = True
        self.assertEqual(rsa_util.get_key_pair(), {"generation": "committed"})

    def test_first_connection_with_autocommit_disabled_does_not_publish_a_key(self):
        self.db.connection = None
        self.db.settings_dict["AUTOCOMMIT"] = False
        self.load.return_value = {"generation": "manual"}
        self.assertEqual(rsa_util.get_key_pair(), self.load.return_value)
        self.assertIsNone(self.cache.get(self.key, version=self.version))
        self.db.get_autocommit.assert_not_called()

    @skipUnless(apps.is_installed("models_provider"), "Web startup only")
    def test_startup_expires_current_and_legacy_keys_only(self):
        for key in (self.key, "rsa_key", "other"):
            self.cache.set(key, "cached", version=self.version)
        with (
            patch.object(event, "RedisLock"),
            patch.object(event, "QuerySet"),
            patch.object(event, "update_execute"),
            patch.object(event, "cache", self.cache),
        ):
            event.run()
        self.assertIsNone(self.cache.get(self.key, version=self.version))
        self.assertIsNone(self.cache.get("rsa_key", version=self.version))
        self.assertEqual(self.cache.get("other", version=self.version), "cached")


class RSAInitializationTests(TransactionTestCase):
    def setUp(self):
        self.rows = rsa_util.SystemSetting.objects.filter(type=rsa_util.SettingType.RSA.value)
        self.rows.delete()
        self.cache = LocMemCache(self.id(), {})
        self.addCleanup(self.cache.clear)
        self.enterContext(patch.object(rsa_util, "rsa_cache", self.cache))

    def test_concurrent_first_reads_use_the_same_stored_pair(self):
        barrier = Barrier(2, timeout=10)

        def generate():
            index = barrier.wait()
            return {"key": f"public-{index}".encode(), "value": f"private-{index}".encode()}

        def load():
            try:
                return rsa_util.get_key_pair_by_sql()
            finally:
                connections.close_all()

        with patch.object(rsa_util, "generate", side_effect=generate), ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(load) for _ in range(2)]
            pairs = [future.result(timeout=15) for future in futures]
        self.assertEqual(pairs, [self.rows.get().meta] * 2)
        with patch.object(rsa_util, "generate", side_effect=AssertionError("unexpected key generation")):
            self.assertEqual(rsa_util.get_key_pair(), pairs[0])
        with self.assertNumQueries(0):
            self.assertEqual(rsa_util.get_key_pair(), pairs[0])

    def test_rollback_does_not_publish_a_generated_pair(self):
        with patch.object(rsa_util, "generate", return_value={"key": b"public", "value": b"private"}):
            with transaction.atomic():
                self.assertEqual(rsa_util.get_key_pair()["key"], "public")
                transaction.set_rollback(True)
        self.assertFalse(self.rows.exists())
        self.assertIsNone(self.cache.get(rsa_util.key_pair_cache_key(), version=rsa_util.cache_version))
