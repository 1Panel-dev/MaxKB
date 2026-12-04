# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： file_reply.py
@date：2026/12/4
@desc: 文件回复:按 file_id 鉴权后从文件表取文件名与大小,前端按扩展名渲染
"""

import ast
import json
import re
from typing import List

import uuid_utils.compat as uuid

from application.workflow.file_access import get_authorized_file
from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.message.struct.file_content import FileContent
from application.workflow.nodes.reply_node.handle.reply_base_handle import ReplyBaseHandle
from application.workflow.status import Status

OSS_FILE_PREFIX = "/oss/file/"


def _parse_text(text: str):
    """回复文本可能是 JSON、Python 字面量(模板渲染列表/字典)或以逗号、空白分隔的 file_id / 文件地址"""
    text = text.strip()
    if not text:
        return []
    for parse in (json.loads, ast.literal_eval):
        try:
            parsed = parse(text)
        except (ValueError, SyntaxError):
            continue
        if not isinstance(parsed, str):
            return parsed
    return [token for token in re.split(r"[\s,]+", text) if token]


def _token_to_file_id(token: str):
    token = token.strip()
    if OSS_FILE_PREFIX in token:
        token = token.split(OSS_FILE_PREFIX, 1)[1].split("?", 1)[0].split("/", 1)[0]
    return token or None


def to_file_id_list(value):
    """
    把回复值归一化为 file_id 列表(保持顺序、去重)。
    支持 file_id、./oss/file/{file_id} 地址、带 file_id/url 的文件对象,以及它们组成的列表或其文本形式。
    """
    file_id_list = []

    def collect(item):
        if item is None:
            return
        if isinstance(item, (list, tuple)):
            for child in item:
                collect(child)
        elif isinstance(item, dict):
            if item.get("file_id"):
                collect(str(item.get("file_id")))
            elif isinstance(item.get("url"), str):
                collect(item.get("url"))
        elif isinstance(item, str):
            file_id = _token_to_file_id(item)
            if file_id and file_id not in file_id_list:
                file_id_list.append(file_id)

    collect(_parse_text(value) if isinstance(value, str) else value)
    return file_id_list


class FileReply(ReplyBaseHandle):
    def support(self, content_type: str) -> bool:
        return content_type == "FILE"

    def get_answer(self, node, value):
        workflow_params = node.get_workflow_parameters()
        file_list = []
        for file_id in to_file_id_list(value):
            # 与图片理解等节点一致:只允许发起者本人或根资源的文件,无权限直接拒绝
            file = get_authorized_file(file_id, workflow_params)
            file_list.append(
                {
                    "file_id": str(file.id),
                    "name": file.file_name,
                    "url": f"./oss/file/{file.id}",
                    "size": file.file_size,
                }
            )
        return file_list

    def to_content_list(self, answer, node_info: NodeInfo, position: Position) -> List[Content]:
        if not answer:
            return []
        return [FileContent(str(uuid.uuid7()), answer, Status.SUCCESS, node_info, position)]
