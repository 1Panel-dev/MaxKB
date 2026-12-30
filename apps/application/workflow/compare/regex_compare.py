# coding=utf-8
"""
@project: maxkb
@Author：wangliang181230
@file： regex_compare.py
@date：2026/3/30 12:11
@desc:
"""

import re

from .compare import Compare
from common.cache.mem_cache import MemCache
from common.utils.logger import maxkb_logger

match_cache = MemCache(
    "regex",
    {
        "TIMEOUT": 3600,  # 缓存有效期为 1 小时
        "OPTIONS": {
            "MAX_ENTRIES": 500,  # 最多缓存 500 个条目
            "CULL_FREQUENCY": 10,  # 达到上限时，删除约 1/10 的缓存
        },
    },
)


def _never_match(_value):
    return None


def compile_and_cache(regex):
    match = match_cache.get(regex)
    if not match:
        try:
            match = re.compile(regex).fullmatch
        except (re.error, OverflowError, RecursionError) as e:
            # 非法正则按不匹配处理并缓存，避免条件节点崩溃，也避免每次比较都重复告警
            maxkb_logger.warning(f"Invalid regex in condition: {regex!r}, {e}")
            match = _never_match
        match_cache.set(regex, match)
    return match


class RegexCompare(Compare):
    def compare(self, source_value, compare, target_value):
        match = compile_and_cache(str(target_value))
        return bool(match(str(source_value)))
