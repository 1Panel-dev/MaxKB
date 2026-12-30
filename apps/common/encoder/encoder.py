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
import re
import uuid

from django.core.files.uploadedfile import InMemoryUploadedFile, TemporaryUploadedFile

# 只匹配真正的 NUL 转义：前面有偶数个反斜杠。原文里字面的 \u0000 编码后是 \\u0000，不能匹配
_NUL_ESCAPE = re.compile(r"(?<!\\)((?:\\\\)*)\\u0000")


class SystemEncoder(json.JSONEncoder):
    def encode(self, obj):
        # 先序列化为字符串
        json_str = super().encode(obj)
        # 移除所有空字符
        return _NUL_ESCAPE.sub(r"\1", json_str)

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
