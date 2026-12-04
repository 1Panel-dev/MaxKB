# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： text_reply.py
@date：2026/12/4
@desc: 文本回复
"""

from typing import List

import uuid_utils.compat as uuid

from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.message.struct.text_content import TextContent
from application.workflow.nodes.reply_node.handle.reply_base_handle import ReplyBaseHandle, to_text
from application.workflow.status import Status


class TextReply(ReplyBaseHandle):
    def support(self, content_type: str) -> bool:
        return content_type == "TEXT"

    def get_answer(self, node, value):
        return to_text(value)

    def to_content_list(self, answer, node_info: NodeInfo, position: Position) -> List[Content]:
        return [TextContent(str(uuid.uuid7()), answer, Status.SUCCESS, node_info, position)]
