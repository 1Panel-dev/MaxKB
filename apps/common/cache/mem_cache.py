# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： mem_cache.py
@date：2024/3/6 11:20
@desc:
"""

from django.core.cache.backends.base import DEFAULT_TIMEOUT
from django.core.cache.backends.locmem import LocMemCache


class MemCache(LocMemCache):
    def __init__(self, name, params):
        super().__init__(name, params)

    def set(self, key, value, timeout=DEFAULT_TIMEOUT, version=None):
        key = self.make_and_validate_key(key, version=version)
        pickled = value
        with self._lock:
            self._set(key, pickled, timeout)

    def get(self, key, default=None, version=None):
        key = self.make_and_validate_key(key, version=version)
        with self._lock:
            if self._has_expired(key):
                self._delete(key)
                return default
            pickled = self._cache[key]
            self._cache.move_to_end(key, last=False)
        return pickled

    def clear_by_application_id(self, application_id):
        with self._lock:
            delete_keys = []
            for key, value in self._cache.items():
                application = getattr(value, "application", None)
                if application is not None and application.id is not None and str(application.id) == application_id:
                    delete_keys.append(key)
            for key in delete_keys:
                self._delete(key)

    def clear_timeout_data(self):
        with self._lock:
            # _cache 中已是带前缀的内部 key, 不能再传给 get(), 否则会重复加前缀导致清理失效
            expired_keys = [key for key in self._cache if self._has_expired(key)]
            for key in expired_keys:
                self._delete(key)
