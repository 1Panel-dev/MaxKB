# coding=utf-8
"""
@project: MaxKB
@Author：虎
@file： SystemEncoder.py
@date：2025/3/17 16:38
@desc:
"""

import datetime
import decimal
import json
import uuid

from django.core.files.uploadedfile import InMemoryUploadedFile, TemporaryUploadedFile


def _strip_nul(obj):
    if isinstance(obj, str):
        return obj.replace("\x00", "")
    if isinstance(obj, dict):
        return {_strip_nul(key): _strip_nul(value) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_strip_nul(item) for item in obj]
    return obj


class SystemEncoder(json.JSONEncoder):
    def encode(self, obj):
        # 编码前移除真实的 NUL 字符。不能对编码后的字符串做
        # replace('\\u0000', '')：原文里字面的 "\u0000" 文本编码后是
        # "\\u0000"，替换会吃掉一个反斜杠，把文本改成退格符甚至非法 JSON。
        return super().encode(_strip_nul(obj))

    def default(self, obj):
        if isinstance(obj, uuid.UUID):
            return str(obj)
        if isinstance(obj, datetime.datetime):
            return obj.strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(obj, decimal.Decimal):
            return float(obj)
        if isinstance(obj, InMemoryUploadedFile):
            return {"name": obj.name, "size": obj.size}
        if isinstance(obj, TemporaryUploadedFile):
            return {"name": obj.name, "size": obj.size}
        else:
            return json.JSONEncoder.default(self, obj)
