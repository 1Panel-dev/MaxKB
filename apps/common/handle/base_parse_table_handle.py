# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： base_parse_qa_handle.py
@date：2024/5/21 14:56
@desc:
"""

from abc import ABC, abstractmethod


def dedupe_headers(headers):
    """Make column headers unique so dict-based rows keep every column.

    Rows are built as ``{header: value}``; with a repeated header such as
    ``["备注", "备注"]`` the later column silently overwrote the earlier one.
    Later occurrences get a ``(2)``, ``(3)`` ... suffix.
    """
    seen = {}
    result = []
    for header in headers:
        count = seen.get(header, 0) + 1
        seen[header] = count
        result.append(header if count == 1 else f"{header} ({count})")
    return result


class BaseParseTableHandle(ABC):
    @abstractmethod
    def support(self, file, get_buffer):
        pass

    @abstractmethod
    def handle(self, file, get_buffer, save_image):
        pass

    @abstractmethod
    def get_content(self, file, save_image):
        pass
