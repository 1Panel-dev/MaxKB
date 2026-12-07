# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： echarts_reply.py
@date：2026/12/4
@desc: ECharts 图表回复,内容为 ECharts 官方示例式脚本(给 option 赋值),前端在沙箱 iframe 中执行并渲染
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
        # 脚本原样输出;引用的对象变量视为图表配置,转为 option 赋值脚本
        if isinstance(value, dict):
            return f"option = {json.dumps(value, ensure_ascii=False)};"
        return to_text(value)

    def to_content_list(self, answer, node_info: NodeInfo, position: Position) -> List[Content]:
        return [EchartsContent(str(uuid.uuid7()), answer, Status.SUCCESS, node_info, position)]
