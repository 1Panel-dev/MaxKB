# coding=utf-8
"""
@project: MaxKB
@file:    __init__.py
@desc:    按函数名路由到各自的实现，每个函数一个文件。
"""

from ..base_function import BaseKnowledgeFunction
from .read_context import ReadContext
from .read_paragraph import ReadParagraph
from .search_keywords import SearchKeywords
from .search_knowledge import SearchKnowledge


def build_function_map(function_list: list[BaseKnowledgeFunction]) -> dict[str, BaseKnowledgeFunction]:
    function_map = {function.name: function for function in function_list}
    if len(function_map) != len(function_list):
        raise RuntimeError(f"Duplicate knowledge function name: {[function.name for function in function_list]}")
    return function_map


# 导入时创建实例，未实现完整接口或重名会直接报错
FUNCTIONS = build_function_map([SearchKnowledge(), SearchKeywords(), ReadParagraph(), ReadContext()])


def get_function(function_name) -> BaseKnowledgeFunction:
    """
    根据函数名获取实现
    @param function_name: 函数名
    @return: 函数实现
    """
    function = FUNCTIONS.get(function_name)
    if function is None:
        raise ValueError(f"Unknown function: {function_name}")
    return function
