# coding=utf-8
"""
@project: MaxKB
@file:    search_keywords.py
@desc:    关键词全文检索，支持 limit / offset 分页
"""

from ..base_function import BaseKnowledgeFunction, Param
from .common import NodeRetrieval, to_int, to_text


class SearchKeywords(BaseKnowledgeFunction):
    name = "search_keywords"
    params = [
        Param("keywords", to_text, required=True),
        Param("limit", to_int),
        Param("offset", to_int),
    ]

    def execute(self, retrieval: NodeRetrieval, **params) -> str:
        return retrieval.search_keywords(**params)
