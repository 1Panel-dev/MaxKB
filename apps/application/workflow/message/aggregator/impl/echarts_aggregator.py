# coding=utf-8
"""
@project: MaxKB
@file： echarts_aggregator.py
@date：2026/12/4
@desc: EchartsContent 聚合器
"""

from application.workflow.message.aggregator.content_aggregator import ContentAggregator
from application.workflow.message.struct.echarts_content import EchartsContent


class EchartsAggregator(ContentAggregator[EchartsContent]):
    """
    图表内容聚合器
    与 <echarts_rander> 标签内容一致,按顺序拼接内容块
    """

    def aggregate(self, prev: EchartsContent, chunk: EchartsContent) -> EchartsContent:
        if prev is None:
            return chunk
        return EchartsContent(
            chunk.id or prev.id,
            (prev.content or "") + (chunk.content or ""),
            chunk.status or prev.status,
            chunk.node_info or prev.node_info,
            chunk.position or prev.position,
        )
