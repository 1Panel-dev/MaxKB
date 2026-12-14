# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： file_content.py
@date：2026/12/4
@desc: 文件内容,前端按文件类型渲染(图片预览、音视频播放、其他文件下载)
"""

from typing import Dict, List, Optional

from application.workflow.content_type import ContentType
from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.status import Status


class FileContent(Content):
    """
    file_list 中每一项:
        file_id: 文件 id
        name: 文件名(前端据扩展名决定图标与渲染方式)
        url: 访问地址
        size: 文件大小(字节,可选)
    """

    def __init__(
        self,
        _id,
        file_list: Optional[List[Dict]],
        status: Status,
        node_info: NodeInfo,
        position: Position,
        **kwargs,
    ):
        self.file_list = list(file_list or [])
        super().__init__(_id, status, ContentType.FILE, node_info, position, **kwargs)

    @classmethod
    def from_dict(cls, data: dict):
        return cls(data.get("id"), data.get("file_list"), **cls._base_from_dict(data, "file_list"))

    def to_dict(self):
        result = super().to_dict()
        result["file_list"] = self.file_list
        return result
