# coding=utf-8
"""
@project: MaxKB
@Author：虎虎虎
@file： content.py
@date：2026/6/30 15:38
@desc:
"""

from enum import Enum
from typing import Optional

from application.workflow.content_type import ContentType
from application.workflow.status import Status


def _parse_status(value):
    """还原 to_dict 写出的状态值；不是枚举值的原样保留，再次 to_dict 时按 str 写回，结果不变。"""
    try:
        return Status(value)
    except ValueError:
        return value


class NodeInfo:
    def __init__(self, _id: str, name: str, status: Status):
        self.id = _id
        self.name = name
        self.status = status

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> Optional["NodeInfo"]:
        if not data:
            return None
        return cls(data.get("id"), data.get("name"), _parse_status(data.get("status")))

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status.value if hasattr(self.status, "value") else str(self.status),
        }


class Position:
    def __init__(self, _id: str, index: Optional[int] = None, children: Optional["Position"] = None):
        self.id = _id
        self.index = index
        self.children = children

    @classmethod
    def from_dict(cls, data: Optional[dict]) -> Optional["Position"]:
        if not data:
            return None
        return cls(data.get("id"), data.get("index"), cls.from_dict(data.get("children")))

    def to_dict(self):
        return {
            "id": self.id,
            "index": self.index,
            "children": self.children.to_dict() if self.children else None,
        }


class Content:
    _BASE_KEYS = frozenset(("id", "type", "status", "node_info", "position"))

    def __init__(self, _id, status: Status, _type: ContentType, node_info: NodeInfo, position: Position, **kwargs):
        self.id = _id
        self.status = status
        self.type = _type
        self.node_info = node_info
        self.position = position
        self.extra = kwargs

    @classmethod
    def _base_from_dict(cls, data: dict, *own_keys: str) -> dict:
        """
        子类 from_dict 的公共部分：还原 status / node_info / position，其余字段作为 extra 原样带回
        （to_dict 时 extra 是平铺写出的）。own_keys 为子类 to_dict 自己写出的字段，不计入 extra。
        返回值按关键字参数传给子类构造函数。
        """
        skip = cls._BASE_KEYS.union(own_keys)
        return {
            "status": _parse_status(data.get("status")),
            "node_info": NodeInfo.from_dict(data.get("node_info")),
            "position": Position.from_dict(data.get("position")),
            **{k: v for k, v in data.items() if k not in skip},
        }

    def to_dict(self):
        result = {
            "id": self.id,
            "type": self.type.value if hasattr(self.type, "value") else str(self.type),
            "status": self.status.value if hasattr(self.status, "value") else str(self.status),
            "node_info": self.node_info.to_dict() if self.node_info else None,
            "position": self.position.to_dict() if self.position else None,
        }
        if self.extra:
            result.update(self.extra)
        return result
