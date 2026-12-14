# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： reasoning_content.py
@date：2026/6/30 16:07
@desc:
"""

from application.workflow.content_type import ContentType
from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.status import Status


class ReasoningContent(Content):
    def __init__(self, _id, content: str, status: Status, node_info: NodeInfo, position: Position, **kwargs):
        self.content = content
        super().__init__(_id, status, ContentType.REASONING, node_info, position, **kwargs)

    @classmethod
    def from_dict(cls, data: dict):
        return cls(data.get("id"), data.get("content"), **cls._base_from_dict(data, "content"))

    def to_dict(self):
        result = super().to_dict()
        result["content"] = self.content
        return result
