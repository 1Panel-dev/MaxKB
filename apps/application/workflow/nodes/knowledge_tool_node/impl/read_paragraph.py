# coding=utf-8
"""
@project: MaxKB
@file:    read_paragraph.py
@desc:    按行读取一个分段
"""

from ..base_function import BaseKnowledgeFunction, Param
from .common import NodeRetrieval, to_int, to_paragraph_id


class ReadParagraph(BaseKnowledgeFunction):
    name = "read_paragraph"
    params = [
        Param("paragraph_id", to_paragraph_id, required=True),
        Param("start_line", to_int),
        Param("line_count", to_int),
    ]

    def execute(self, retrieval: NodeRetrieval, **params) -> str:
        return retrieval.read_paragraph(**params)
