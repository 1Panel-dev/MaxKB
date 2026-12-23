# coding=utf-8
"""
@project: MaxKB
@file： failure_aggregator.py
@date：2026/12/23
@desc: FailureContent 聚合器
"""

from application.workflow.message.aggregator.content_aggregator import ContentAggregator
from application.workflow.message.struct.failure_content import FailureContent


class FailureAggregator(ContentAggregator[FailureContent]):
    """
    错误内容聚合器
    与前端 FAILURE 聚合规则一致,按顺序拼接内容块
    """

    def aggregate(self, prev: FailureContent, chunk: FailureContent) -> FailureContent:
        if prev is None:
            return chunk
        result = FailureContent(
            prev.id, (prev.content or "") + (chunk.content or ""), prev.status, prev.node_info, prev.position
        )
        self.merge_base_fields(prev, chunk, result)
        return result
