# coding=utf-8
"""
@project: MaxKB
@file:    base_function.py
@desc:    知识库函数的统一接口。新增函数时在 impl 下新建文件继承 BaseKnowledgeFunction，并在 impl/__init__.py 登记。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from .impl.common import NodeRetrieval


@dataclass(frozen=True)
class Param:
    """函数参数定义"""

    # 参数名，与前端 params 的键一致
    name: str
    # 转换函数 (参数名, 参数值) -> 转换后的值，无法转换时抛出 ToolException
    convert: Callable[[str, Any], Any]
    # 非必填参数为空时不传给 execute，使用函数默认值
    required: bool = False


class BaseKnowledgeFunction(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """函数名，与前端 function_name 一致，用于路由"""

    @property
    @abstractmethod
    def params(self) -> list[Param]:
        """参数定义"""

    @abstractmethod
    def execute(self, retrieval: "NodeRetrieval", **params) -> str:
        """
        执行函数
        @param retrieval: 检索会话，已限定检索范围和权限
        @param params:    按 params 定义转换后的参数
        @return: 返回给智能体的文本，没有结果时说明原因。智能体调整参数即可纠正的错误抛出 ToolException，
                 会写入 result 且节点不失败；其他异常使节点失败
        """
