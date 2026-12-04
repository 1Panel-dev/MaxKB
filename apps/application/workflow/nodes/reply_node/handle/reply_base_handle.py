# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： reply_base_handle.py
@date：2026/12/4
@desc: 指定回复内容处理器:每种回复格式(content_type)一个实现
"""

from abc import ABC, abstractmethod
from typing import List

from application.workflow.message.struct.content import Content, NodeInfo, Position


class ReplyBaseHandle(ABC):
    @abstractmethod
    def support(self, content_type: str) -> bool:
        pass

    @abstractmethod
    def get_answer(self, node, value):
        """
        把回复值归一化为节点输出 answer
        @param node: 指定回复节点
        @param value: 引用变量的值或渲染后的回复文本
        """
        pass

    @abstractmethod
    def to_content_list(self, answer, node_info: NodeInfo, position: Position) -> List[Content]:
        """把 answer 转换为输出给前端的内容"""
        pass


def to_text(value):
    return "" if value is None else str(value)
