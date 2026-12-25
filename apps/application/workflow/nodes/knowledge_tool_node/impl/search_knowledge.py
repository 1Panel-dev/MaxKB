# coding=utf-8
"""
@project: MaxKB
@file:    search_knowledge.py
@desc:    语义（混合）检索，支持文本和图片，取 topN，不分页
"""

from django.utils.translation import gettext as _

from ..base_function import BaseKnowledgeFunction, Param
from .common import NodeRetrieval, to_image_list, to_int, to_text


class SearchKnowledge(BaseKnowledgeFunction):
    name = "search_knowledge"
    params = [
        Param("query", to_text),
        Param("image_list", to_image_list),
        Param("limit", to_int),
    ]

    def execute(self, retrieval: NodeRetrieval, **params) -> str:
        # 都没填时不检索也不报错，只返回提示，流程继续执行
        if not params.get("query") and not params.get("image_list"):
            return _("query and image_list cannot both be empty")
        return retrieval.search_knowledge(**params)
