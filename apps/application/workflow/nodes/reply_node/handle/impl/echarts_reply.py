# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： echarts_reply.py
@date：2026/12/4
@desc: ECharts 图表回复,与 <echarts_rander> 标签渲染一致:内容即标签内的内容,前端用 ECharts 渲染
"""

import json
from typing import List

import uuid_utils.compat as uuid

from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.message.struct.echarts_content import EchartsContent
from application.workflow.nodes.reply_node.handle.reply_base_handle import ReplyBaseHandle, to_text
from application.workflow.status import Status


class EchartsReply(ReplyBaseHandle):
    def support(self, content_type: str) -> bool:
        return content_type == "ECHARTS"

    def get_answer(self, node, value):
        # 文本原样输出;引用的对象变量序列化为 JSON,与标签内容格式一致
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        return to_text(value)

    def to_content_list(self, answer, node_info: NodeInfo, position: Position) -> List[Content]:
        return [EchartsContent(str(uuid.uuid7()), answer, Status.SUCCESS, node_info, position)]
