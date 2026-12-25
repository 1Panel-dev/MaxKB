# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： tool_reply.py
@date：2026/12/4
@desc: 工具调用回复,输出为工具卡片
"""

import json
from typing import List

import uuid_utils.compat as uuid
from django.utils.translation import gettext_lazy as _

from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.message.struct.tool_content import ToolContent
from application.workflow.nodes.reply_node.handle.reply_base_handle import ReplyBaseHandle, to_text
from application.workflow.status import Status


def _to_json_text(value):
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _first(item: dict, *keys):
    for key in keys:
        if item.get(key) is not None:
            return item.get(key)
    return None


def to_tool_list(value):
    """
    把工具回复内容归一化为工具调用列表。
    支持对象或对象数组(或其 JSON 字符串),元素字段:
    id 调用id(缺省自动生成) / name 函数名 / arguments 参数 / content 工具结果;
    同时兼容 toolName、functionArguments、function_name、function_arguments、result 写法。
    """
    # 引用未执行分支上的节点变量时取值为 None,按无工具调用处理
    if value is None:
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value) if value.strip() else []
        except ValueError:
            raise Exception(_("Tool reply content must be a JSON object or array"))
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, list):
        raise Exception(_("Tool reply content must be a JSON object or array"))
    return [
        {
            "id": to_text(item.get("id")) or str(uuid.uuid7()),
            "name": to_text(_first(item, "name", "toolName", "tool_name", "function_name")),
            "arguments": _to_json_text(_first(item, "arguments", "functionArguments", "function_arguments")),
            "content": _to_json_text(_first(item, "content", "result")),
        }
        for item in value
        if isinstance(item, dict)
    ]


class ToolReply(ReplyBaseHandle):
    def support(self, content_type: str) -> bool:
        return content_type == "TOOL"

    def get_answer(self, node, value):
        return to_tool_list(value)

    def to_content_list(self, answer, node_info: NodeInfo, position: Position) -> List[Content]:
        return [
            ToolContent(
                tool["id"], tool["name"], tool["arguments"], tool["content"], Status.SUCCESS, node_info, position
            )
            for tool in answer
        ]
