"""
@project: MaxKB
@file： resume_slot.py
@desc: 续传连接名额。同一条记录只保留最新的续传：刷新页面时旧连接要等下一次心跳写失败才会被发现，
       因此让旧的退出，而不是拒绝新的。不同记录互不影响。
       被挤掉的续传可能在别的进程里，当前持有者写在 Redis，由各续传在 should_stop 里轮询比对。
       Redis 不可用时一律放行，续传本身不受影响。
"""

import time
import uuid

from application.workflow.message_queue import DEFAULT_TTL
from common.utils.logger import maxkb_logger

# 查询当前持有者的最小间隔（秒），实际间隔还受 XREAD 阻塞窗口约束
CHECK_INTERVAL = 1.0
# 持有者 key 的过期时长与续期间隔（秒）：续传期间持续续期，进程异常退出后自动清理
KEY_TTL = DEFAULT_TTL
REFRESH_INTERVAL = 60

# 仍由自己持有时才删除，避免旧续传退出时删掉新续传的名额
_RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  redis.call('DEL', KEYS[1])
end
return 1
"""


def _redis():
    from django_redis import get_redis_connection

    return get_redis_connection("default")


class ResumeSlot:
    """一条续传连接占用的名额：开始时 acquire，循环里用 check_evicted 轮询是否被挤掉，结束时 release。"""

    def __init__(self, record_id: str, namespace: str = "resume", redis=None):
        self._redis = redis
        self.token = uuid.uuid4().hex
        self._key = f"{namespace}:record:{record_id}"
        self._next_check = 0.0
        self._next_refresh = 0.0
        self.evicted = False

    def _client(self):
        if self._redis is None:
            self._redis = _redis()
        return self._redis

    def acquire(self) -> None:
        try:
            self._client().set(self._key, self.token, ex=KEY_TTL)
        except Exception as e:
            maxkb_logger.warning(f"Resume slot acquire failed [{self._key}]: {e}")
        now = time.monotonic()
        self._next_check = now + CHECK_INTERVAL
        self._next_refresh = now + REFRESH_INTERVAL

    def check_evicted(self) -> bool:
        """是否已被同记录的新续传挤掉。限频查询，持有者缺失或 Redis 出错时按未挤掉处理。"""
        if self.evicted:
            return True
        now = time.monotonic()
        if now < self._next_check:
            return False
        self._next_check = now + CHECK_INTERVAL
        try:
            redis = self._client()
            holder = redis.get(self._key)
            if isinstance(holder, bytes):
                holder = holder.decode()
            if holder is not None and holder != self.token:
                self.evicted = True
                return True
            if now >= self._next_refresh:
                self._next_refresh = now + REFRESH_INTERVAL
                redis.expire(self._key, KEY_TTL)
        except Exception as e:
            maxkb_logger.warning(f"Resume slot check failed [{self._key}]: {e}")
        return False

    def release(self) -> None:
        try:
            self._client().eval(_RELEASE, 1, self._key, self.token)
        except Exception as e:
            maxkb_logger.warning(f"Resume slot release failed [{self._key}]: {e}")
