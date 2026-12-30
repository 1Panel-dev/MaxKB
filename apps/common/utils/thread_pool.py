# coding=utf-8
"""
@project: MaxKB
@Author:  虎虎虎
@file:    thread_pool.py
@date:    2026/10/20
@desc:    线程层"业务完成 vs 取消"并发等待工具
"""

import threading

from django.db import close_old_connections, connection


def release_connection_before_wait():
    """等待工作流或外部服务前归还当前线程的空闲连接，不新建连接或打断事务。"""
    if connection.connection is not None and not connection.in_atomic_block and connection.get_autocommit():
        connection.close()


class CancelEvent(threading.Event):
    """支持回调的取消事件:置位时唤醒等待方,等待方无需为它单独占用线程或轮询。"""

    def __init__(self):
        super().__init__()
        self._callback_lock = threading.Lock()
        self._callbacks = set()

    def set(self):
        # 置位与取出回调在同一把锁内完成,避免与 add_callback 并发时漏掉通知
        with self._callback_lock:
            super().set()
            callbacks = list(self._callbacks)
        for callback in callbacks:
            callback()

    def add_callback(self, callback):
        """注册置位回调;已置位则立即在当前线程调用。"""
        with self._callback_lock:
            if not self.is_set():
                self._callbacks.add(callback)
                return
        callback()

    def remove_callback(self, callback):
        with self._callback_lock:
            self._callbacks.discard(callback)


def await_complete_or_cancel(done_event, cancel_event, on_cancel):
    """
    线程层并发等待"业务完成(done_event)"与"取消信号(cancel_event)"任一先到
    :param done_event: 完成事件,须为单次调用独享;取消时也会被置位以唤醒等待
    :param cancel_event: 中断事件(CancelEvent)
    :param on_cancel: 对应的取消函数
    :return:是否取消
    """

    cancel_event.add_callback(done_event.set)
    try:
        done_event.wait()
    finally:
        cancel_event.remove_callback(done_event.set)
    if cancel_event.is_set():
        on_cancel()
        return True
    return False


def run_db_task(fn, *args, **kwargs):
    """工作线程没有 Django 请求结束信号，任务结束时主动清理数据库连接。"""
    try:
        return fn(*args, **kwargs)
    finally:
        close_old_connections()
