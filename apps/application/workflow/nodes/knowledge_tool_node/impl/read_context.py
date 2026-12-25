# coding=utf-8
"""
@project: MaxKB
@file:    read_context.py
@desc:    读取前后相邻的分段，不包括当前分段
"""

from ..base_function import BaseKnowledgeFunction, Param
from .common import NodeRetrieval, to_int, to_paragraph_id


class ReadContext(BaseKnowledgeFunction):
    name = "read_context"
    params = [
        Param("paragraph_id", to_paragraph_id, required=True),
        Param("before", to_int),
        Param("after", to_int),
    ]

    def execute(self, retrieval: NodeRetrieval, **params) -> str:
        return retrieval.read_context(**params)
