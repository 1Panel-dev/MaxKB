"""
节点历史上下文:根据 dialogue_type 从历史对话记录中组装 LangChain 消息

- WORKFLOW: 取整个工作流的问答(对话记录的 question / messages)
- NODE:     取本节点在每轮对话中的问答(节点详情里的 question / answer,可附带图片、视频)
"""

from functools import reduce
from typing import Callable, Optional

from langchain_core.messages import AIMessage, HumanMessage


def get_workflow_message(chat_record):
    return [*chat_record.get_human_message(), *chat_record.get_ai_message()]


def get_node_message(
    chat_record,
    runtime_node_id,
    media_key: Optional[str] = None,
    media_type: str = "image_url",
    to_media_url: Optional[Callable[[dict], Optional[str]]] = None,
):
    """
    本节点在该轮对话中的问答,本节点该轮未运行时返回空列表。
    @param media_key: 节点详情中存储媒体的字段(如 image_list / video_list),为空表示纯文本
    @param media_type: 消息内容块类型 image_url / video_url
    @param to_media_url: 把存储的媒体({file_id} / {url})转换为消息中的 url,返回 None 表示忽略
    """
    node_details = chat_record.get_node_details_runtime_node_id(runtime_node_id)
    if node_details is None:
        return []
    question = node_details.get("question") or ""
    media_url_list = []
    if media_key and to_media_url:
        media_url_list = [url for url in map(to_media_url, node_details.get(media_key) or []) if url]
    if media_url_list:
        human_message = HumanMessage(
            content=[
                {"type": "text", "text": question},
                *[{"type": media_type, media_type: {"url": url}} for url in media_url_list],
            ]
        )
    else:
        human_message = HumanMessage(content=question)
    message_list = [human_message]
    answer = node_details.get("answer")
    if answer:
        message_list.append(AIMessage(content=answer))
    return message_list


def get_history_message(history_chat_record, dialogue_number, dialogue_type, runtime_node_id, **media_kwargs):
    """media_kwargs 透传给 get_node_message,仅 NODE 模式使用"""
    start_index = len(history_chat_record) - (dialogue_number or 0)
    return reduce(
        lambda x, y: [*x, *y],
        [
            (
                get_workflow_message(chat_record)
                if dialogue_type == "WORKFLOW"
                else get_node_message(chat_record, runtime_node_id, **media_kwargs)
            )
            for chat_record in history_chat_record[max(start_index, 0) :]
        ],
        [],
    )


def media_detail_url(media) -> Optional[str]:
    """详情展示用:file_id 转为 oss 地址,不读取文件内容"""
    if not isinstance(media, dict):
        return None
    if media.get("file_id"):
        return f"./oss/file/{media.get('file_id')}"
    return media.get("url")
