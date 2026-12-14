"""
@project: MaxKB
@file： run_owner.py
@desc: 进程级心跳。每个进程一个存活 key，由心跳线程续期；运行只记录自己所在的进程。
       进程异常退出（重启、kill、OOM）时无需执行任何代码：存活 key 不再续期、自然过期，
       等待中的续传方据此判定运行中断，不必等到消费超时。
"""

import os
import socket
import threading
import time
from collections.abc import Callable

from django.core.cache import cache

from application.workflow.message_queue import DEFAULT_TTL
from common.utils.logger import maxkb_logger


def _env_number(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, default))
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


# TTL ≥ (N + 1)·I + T：I 为心跳间隔，T 为单次 Redis 调用最长耗时（socket_timeout=5s），
# N 为允许连续续期失败的次数。默认 I=5、T=5、N=4 → TTL=30。
HEARTBEAT_INTERVAL = _env_number("MAXKB_WORKFLOW_HEARTBEAT_INTERVAL", 5)
HEARTBEAT_TTL = int(max(_env_number("MAXKB_WORKFLOW_HEARTBEAT_TTL", 30), HEARTBEAT_INTERVAL * 3))
# 存活 key 连续缺失超过两个心跳间隔才判定失联，单次读到"不存在"不算数。
# key 被意外丢掉（内存淘汰、主从切换）时，下一拍最晚一个间隔后补回；留两倍余量，
# 避免下一拍稍有延迟、而两次检查（间隔取决于 XREAD 阻塞窗口，可达数秒）恰好都落在缺失期内造成误判
OWNER_DEAD_GRACE = HEARTBEAT_INTERVAL * 2
# 等待方查存活 key 的最小间隔（秒）。实际间隔还受 XREAD 阻塞窗口约束，只在消息密集时起限频作用
OWNER_CHECK_INTERVAL = 1.0
# 运行归属的保留时长。正常结束时主动删除，只有异常退出的运行才会留到过期，
# 需长于"最长运行时长 + 队列在最后一条消息后的保留时长（DEFAULT_TTL）"，保证续传期间一定查得到
RUN_OWNER_TTL = 24 * 3600

_lock = threading.Lock()
_owner_id = None
_owner_pid = None
_heartbeat_thread = None
_heartbeat_pid = None


def owner_id() -> str:
    """进程标识：主机名 + pid + 启动时间。按 pid 生成，gunicorn fork 出的 worker 各自不同。"""
    global _owner_id, _owner_pid
    pid = os.getpid()
    if _owner_pid != pid:
        _owner_id = f"{socket.gethostname()}:{pid}:{int(time.time() * 1000)}"
        _owner_pid = pid
    return _owner_id


def _worker_key(owner: str) -> str:
    return f"workflow:worker:{owner}"


def _run_key(record_id: str) -> str:
    return f"workflow:run:{record_id}:owner"


def _beat() -> None:
    cache.set(_worker_key(owner_id()), 1, timeout=HEARTBEAT_TTL)


def _heartbeat_loop() -> None:
    next_beat = time.monotonic()
    while True:
        # 固定节拍：下一拍按计划时间算，不在本拍耗时之上再叠加间隔，避免漂移
        next_beat += HEARTBEAT_INTERVAL
        delay = next_beat - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        else:
            next_beat = time.monotonic()
        try:
            _beat()
        except Exception as e:
            # 续期失败不处理：TTL 留有 N 次失败的余量
            maxkb_logger.warning(f"Workflow heartbeat failed: {e}")


def _ensure_heartbeat() -> None:
    """懒启动心跳线程，每个进程一条；fork 出的子进程不继承线程，按 pid 判断是否需要重建。"""
    global _heartbeat_thread, _heartbeat_pid
    pid = os.getpid()
    if _heartbeat_pid == pid and _heartbeat_thread is not None and _heartbeat_thread.is_alive():
        return
    with _lock:
        if _heartbeat_pid == pid and _heartbeat_thread is not None and _heartbeat_thread.is_alive():
            return
        # 第一拍同步执行：运行刚登记归属时，所在进程的存活 key 必须已经存在
        try:
            _beat()
        except Exception as e:
            maxkb_logger.warning(f"Workflow heartbeat failed: {e}")
        thread = threading.Thread(target=_heartbeat_loop, name="maxkb-workflow-heartbeat", daemon=True)
        thread.start()
        _heartbeat_thread, _heartbeat_pid = thread, pid


def bind(record_id: str) -> None:
    """登记运行所在的进程。写一次即可，不续期。"""
    _ensure_heartbeat()
    try:
        cache.set(_run_key(record_id), owner_id(), timeout=RUN_OWNER_TTL)
    except Exception as e:
        maxkb_logger.warning(f"Workflow run bind failed [{record_id}]: {e}")


def unbind(record_id: str) -> None:
    """运行正常结束时删除归属。提前删除是安全的：查不到归属时按存活处理，只会少判、不会误判。"""
    try:
        cache.delete(_run_key(record_id))
    except Exception as e:
        maxkb_logger.warning(f"Workflow run unbind failed [{record_id}]: {e}")


def owner_alive(record_id: str) -> bool:
    """运行所在的进程是否还活着。查不到归属（未登记或已过期）时不做判定，按存活处理。"""
    owner = cache.get(_run_key(record_id))
    if owner is None:
        return True
    return cache.get(_worker_key(owner)) is not None


def claim_interrupt(record_id: str) -> bool:
    """抢占"由我来写中断"：NX 写入，多个等待方同时判定时只有一个返回 True。"""
    return bool(cache.add(f"workflow:run:{record_id}:interrupted", 1, timeout=DEFAULT_TTL))


class RunOwnerWatch:
    """
    等待方的失联判定：最多每 OWNER_CHECK_INTERVAL 秒查一次，
    运行所在进程的存活 key 连续缺失超过 OWNER_DEAD_GRACE 才回调 on_owner_dead，且只回调一次。
    """

    def __init__(self, record_id: str, on_owner_dead: Callable[[], None]):
        self._record_id = record_id
        self._on_owner_dead = on_owner_dead
        self._next_check = 0.0
        self._missing_since: float | None = None
        self._fired = False

    def check(self) -> None:
        if self._fired:
            return
        now = time.monotonic()
        if now < self._next_check:
            return
        self._next_check = now + OWNER_CHECK_INTERVAL
        try:
            if owner_alive(self._record_id):
                self._missing_since = None
                return
        except Exception as e:
            maxkb_logger.warning(f"Workflow owner check failed [{self._record_id}]: {e}")
            return
        if self._missing_since is None:
            self._missing_since = now
            return
        if now - self._missing_since < OWNER_DEAD_GRACE:
            return
        self._fired = True
        maxkb_logger.warning(f"Workflow owner process is gone, treating run as interrupted: {self._record_id}")
        try:
            self._on_owner_dead()
        except Exception as e:
            maxkb_logger.error(f"Workflow interrupt failed [{self._record_id}]: {e}")
