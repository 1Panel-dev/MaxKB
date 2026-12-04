# coding=utf-8
"""
@project: MaxKB
@Author：虎虎虎
@file： reply_node.py
@date：2026/7/2 10:00
@desc:
"""

from typing import List

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.workflow.common import WorkflowType
from application.workflow.content_type import ContentType
from application.workflow.i_node import INode
from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.nodes.reply_node.handle.impl.echarts_reply import EchartsReply
from application.workflow.nodes.reply_node.handle.impl.file_reply import FileReply
from application.workflow.nodes.reply_node.handle.impl.html_reply import HtmlReply
from application.workflow.nodes.reply_node.handle.impl.text_reply import TextReply
from application.workflow.nodes.reply_node.handle.impl.tool_reply import ToolReply
from application.workflow.nodes.reply_node.handle.reply_base_handle import ReplyBaseHandle
from application.workflow.status import Status

# 回复格式处理器,未匹配时按文本回复
reply_handles: List[ReplyBaseHandle] = [TextReply(), HtmlReply(), ToolReply(), FileReply(), EchartsReply()]
default_reply_handle = reply_handles[0]


def get_reply_handle(content_type: str) -> ReplyBaseHandle:
    return next((handle for handle in reply_handles if handle.support(content_type)), default_reply_handle)


class ReplyNodeSerializer(serializers.Serializer):
    reply_type = serializers.CharField(required=True, label=_("Response Type"))
    # 输出内容类型:TEXT 文本(默认) / HTML / TOOL 工具调用 / FILE 文件 / ECHARTS 图表
    content_type = serializers.ChoiceField(
        required=False, default="TEXT", choices=["TEXT", "HTML", "TOOL", "FILE", "ECHARTS"], label=_("Content Type")
    )
    fields = serializers.ListField(required=False, label=_("Reference Field"))
    content = serializers.CharField(required=False, allow_blank=True, allow_null=True, label=_("Direct answer content"))
    is_result = serializers.BooleanField(required=False, label=_("Whether to return content"))


class ReplyNode(INode):
    serializer_class = ReplyNodeSerializer
    supported_workflow_type_list = [WorkflowType.APPLICATION, WorkflowType.KNOWLEDGE, WorkflowType.TOOL]
    type = "reply-node"

    def write(self, message: Content):
        """is_result 关闭时不向用户输出回复内容(文本/HTML/工具/文件/图表)"""
        if message.type in (
            ContentType.TEXT,
            ContentType.HTML,
            ContentType.TOOL,
            ContentType.FILE,
            ContentType.ECHARTS,
        ) and not self.get_parameters().get("is_result", False):
            return
        super().write(message)

    def execute(self):
        node_params = self.get_parameters()

        reply_type = node_params.get("reply_type")
        fields = node_params.get("fields")
        content = node_params.get("content")
        content_type = node_params.get("content_type") or "TEXT"
        self.data["content_type"] = content_type

        if reply_type == "referencing":
            value = self._get_reference_value(fields)
        else:
            value = self._generate_reply_content(content)

        node_info = NodeInfo(self.get_node_id(), self.get_node_name(), Status.SUCCESS)
        position = Position(self.get_node_id())
        reply_handle = get_reply_handle(content_type)
        answer = reply_handle.get_answer(self, value)
        self.write_context("answer", answer)
        for content_item in reply_handle.to_content_list(answer, node_info, position):
            self.write(content_item)

    def _generate_reply_content(self, prompt):
        if prompt is None:
            return ""
        return self.workflow_manage.generate_prompt(prompt)

    def _get_reference_value(self, fields: List[str]):
        if fields and len(fields) >= 2:
            return self.workflow_manage.get_reference_field(fields[0], fields[1:])
        return ""

    def get_details(self, index: int = 0, position: dict = None, old_details: dict = None, **kwargs):
        details = super().get_details(index, position, old_details, **kwargs)
        details.update(
            {
                "answer": self.get_context("answer"),
                "content_type": self.data.get("content_type", "TEXT"),
            }
        )
        return details
