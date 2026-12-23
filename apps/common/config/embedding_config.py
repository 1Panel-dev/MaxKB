# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： embedding_config.py
@date：2023/10/23 16:03
@desc:
"""

import threading
import time

from common.cache.mem_cache import MemCache

_lock = threading.Lock()
locks = {}


class ModelManage:
    cache = MemCache("model_instances", {})
    up_clear_time = time.time()

    @staticmethod
    def _get_lock(_id):
        lock = locks.get(_id)
        if lock is None:
            with _lock:
                lock = locks.get(_id)
                if lock is None:
                    lock = threading.Lock()
                    locks[_id] = lock

        return lock

    @staticmethod
    def get_model(_id, get_model, *, config_key=None):
        # Keep one slot and lock per model so parameter variations cannot grow the lock table.
        ModelManage.clear_timeout_cache()
        timeout = 60 * 60 * 8
        cached = ModelManage.cache.get(_id)
        if cached is not None and cached[0] == config_key:
            # Remember the provider's opt-out without retaining a client or its credentials.
            instance = cached[1]
            if instance is None:
                return get_model(_id)
            ModelManage.cache.touch(_id, timeout=timeout)
            return instance

        with ModelManage._get_lock(_id):
            cached_key, instance = ModelManage.cache.get(_id, (None, None))
            if instance is None or cached_key != config_key:
                instance = get_model(_id)
                cached_instance = instance if instance.is_cache_model() else None
                ModelManage.cache.set(_id, (config_key, cached_instance), timeout=timeout)
            return instance

    @staticmethod
    def clear_timeout_cache():
        if time.time() - ModelManage.up_clear_time > 60 * 60:
            threading.Thread(target=lambda: ModelManage.cache.clear_timeout_data()).start()
            ModelManage.up_clear_time = time.time()

    @staticmethod
    def delete_key(_id):
        if ModelManage.cache.has_key(_id):
            ModelManage.cache.delete(_id)


class VectorStore:
    from knowledge.vector.pg_vector import PGVector
    from knowledge.vector.milvus_vector import MilvusVector
    from knowledge.vector.base_vector import BaseVectorStore

    instance_map = {
        "pg_vector": PGVector,
        "milvus": MilvusVector,
    }
    instance = None

    @staticmethod
    def get_embedding_vector() -> BaseVectorStore:
        from knowledge.vector.pg_vector import PGVector

        if VectorStore.instance is None:
            from maxkb.const import CONFIG

            # VECTOR_STORE_NAME 显式指定优先；未指定时按 MILVUS_URI 有无自动判断
            # （配了 MILVUS_URI 用 milvus，否则 pg_vector，保证老用户零改动）
            name = CONFIG.get("VECTOR_STORE_NAME")
            if not name:
                name = "milvus" if CONFIG.get("MILVUS_URI") else "pg_vector"
            vector_store_class = VectorStore.instance_map.get(name, PGVector)
            VectorStore.instance = vector_store_class()
        return VectorStore.instance
