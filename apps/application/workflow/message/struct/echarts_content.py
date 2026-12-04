# coding=utf-8
"""
@project: MaxKB
@file： echarts_content.py
@date：2026/12/4
@desc: ECharts 图表内容,content 即 <echarts_rander> 标签内的内容,前端用 ECharts 渲染
"""

from application.workflow.content_type import ContentType
from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.status import Status


class EchartsContent(Content):
    def __init__(self, _id, content: str, status: Status, node_info: NodeInfo, position: Position, **kwargs):
        self.content = content
        super().__init__(_id, status, ContentType.ECHARTS, node_info, position, **kwargs)

    def to_dict(self):
        result = super().to_dict()
        result["content"] = self.content
        return result
