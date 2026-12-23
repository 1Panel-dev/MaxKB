# coding=utf-8
"""
@project: MaxKB
@file： aggregator_factory.py
@date：2026/7/22 16:24
@desc: 聚合器工厂
"""

from typing import Dict, Type, Optional

from application.workflow.content_type import ContentType
from application.workflow.message.aggregator.content_aggregator import ContentAggregator
from application.workflow.message.aggregator.impl import (
    EchartsAggregator,
    FailureAggregator,
    FileAggregator,
    FormAggregator,
    HtmlAggregator,
)
from application.workflow.message.aggregator.impl.reasoning_aggregator import ReasoningAggregator
from application.workflow.message.aggregator.impl.text_aggregator import TextAggregator
from application.workflow.message.aggregator.impl.tool_aggregator import ToolAggregator
from application.workflow.message.struct.content import Content
from application.workflow.message.struct.echarts_content import EchartsContent
from application.workflow.message.struct.failure_content import FailureContent
from application.workflow.message.struct.file_content import FileContent
from application.workflow.message.struct.form_content import FormContent
from application.workflow.message.struct.html_content import HtmlContent
from application.workflow.message.struct.reasoning_content import ReasoningContent
from application.workflow.message.struct.text_content import TextContent
from application.workflow.message.struct.tool_content import ToolContent


class AggregatorFactory:
    """
    聚合器工厂
    根据内容类型获取对应的聚合器
    """

    _aggregators: Dict[Type[Content], ContentAggregator] = {
        TextContent: TextAggregator(),
        ReasoningContent: ReasoningAggregator(),
        ToolContent: ToolAggregator(),
        FormContent: FormAggregator(),
        HtmlContent: HtmlAggregator(),
        FileContent: FileAggregator(),
        EchartsContent: EchartsAggregator(),
        FailureContent: FailureAggregator(),
    }

    # to_dict() 写出的 type 对应的内容类，用于把序列化后的块（如消息队列里的数据）还原后再聚合。
    # 与 _aggregators 一一对应：只还原可聚合的类型
    _content_classes: Dict[str, Type[Content]] = {
        ContentType.TEXT.value: TextContent,
        ContentType.REASONING.value: ReasoningContent,
        ContentType.TOOL.value: ToolContent,
        ContentType.FORM.value: FormContent,
        ContentType.HTML.value: HtmlContent,
        ContentType.FILE.value: FileContent,
        ContentType.ECHARTS.value: EchartsContent,
        ContentType.FAILURE.value: FailureContent,
    }

    @classmethod
    def content_from_dict(cls, data) -> Optional[Content]:
        """
        把 to_dict() 的结果还原成可聚合的内容对象；不可聚合的类型（USAGE、PROGRESS 等）返回 None。
        """
        if not isinstance(data, dict):
            return None
        content_class = cls._content_classes.get(data.get("type"))
        return content_class.from_dict(data) if content_class else None

    @classmethod
    def get_aggregator(cls, content_class: Type[Content]) -> ContentAggregator:
        """
        获取聚合器

        @param content_class: 内容类型
        @return: 聚合器实例
        @raises ValueError: 如果找不到对应的聚合器
        """
        aggregator = cls._aggregators.get(content_class)
        if aggregator is None:
            raise ValueError(f"No aggregator found for class: {content_class.__name__}")
        return aggregator

    @classmethod
    def get_aggregator_optional(cls, content_class: Type[Content]) -> Optional[ContentAggregator]:
        """
        获取聚合器（可选）

        @param content_class: 内容类型
        @return: 聚合器实例或None
        """
        return cls._aggregators.get(content_class)

    @classmethod
    def is_aggregatable(cls, chunk: Content) -> bool:
        """
        判断给定的内容对象是否可以被聚合

        @param chunk: 内容对象实例
        @return: True 表示有对应的聚合器，False 表示没有
        """
        if chunk is None:
            return False
        return type(chunk) in cls._aggregators
