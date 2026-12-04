# coding=utf-8
"""
@project: MaxKB
@file： file_aggregator.py
@date：2026/12/4
@desc: FileContent 聚合器
"""

from application.workflow.message.aggregator.content_aggregator import ContentAggregator
from application.workflow.message.struct.file_content import FileContent


def _file_key(file: dict):
    return file.get("file_id") or file.get("url")


class FileAggregator(ContentAggregator[FileContent]):
    """
    文件内容聚合器
    按顺序追加文件,file_id(无则 url)相同的文件后到覆盖先到
    """

    def aggregate(self, prev: FileContent, chunk: FileContent) -> FileContent:
        if prev is None:
            return chunk
        file_list = list(prev.file_list)
        key_to_index = {_file_key(file): index for index, file in enumerate(file_list) if _file_key(file)}
        for file in chunk.file_list:
            key = _file_key(file)
            if key and key in key_to_index:
                file_list[key_to_index[key]] = file
            else:
                if key:
                    key_to_index[key] = len(file_list)
                file_list.append(file)
        result = FileContent(prev.id, file_list, prev.status, prev.node_info, prev.position)
        self.merge_base_fields(prev, chunk, result)
        return result
