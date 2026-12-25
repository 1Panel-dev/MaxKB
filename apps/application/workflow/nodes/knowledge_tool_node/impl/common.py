# coding=utf-8
"""
@project: MaxKB
@file:    common.py
@desc:    四个函数共用的检索会话与参数转换。引用的变量类型不固定，统一转换为函数参数的类型。
"""

import json
import uuid

from django.utils.translation import gettext as _
from langchain_core.tools import ToolException

from application.workflow.nodes.ai_chat_node.tools.knowledge import DEFAULT_LIMIT, KnowledgeRetrieval
from knowledge.models import SearchMode
from knowledge.services.multimodal_retrieval import QueryImageError, load_image_query_inputs
from models_provider.tools import get_model_instance_by_model_workspace_id


def is_empty(value):
    return value is None or value == [] or (isinstance(value, str) and not value.strip())


def to_text(_name, value):
    return str(value)


def to_int(name, value):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ToolException(f"{name} must be an integer") from None


def to_id_list(value):
    """引用的检索范围可能是列表、JSON 字符串或单个 ID。"""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    return [str(item) for item in (value if isinstance(value, list) else [value])]


def to_image_list(name, value):
    """接受上游的图片列表、单张图片或 file_id，多个 file_id 可用 JSON 数组。@return: file_id 列表"""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    file_ids = []
    for item in value if isinstance(value, list) else [value]:
        file_id = item.get("file_id") if isinstance(item, dict) else item
        try:
            file_ids.append(str(uuid.UUID(str(file_id).strip())))
        except ValueError:
            raise ToolException(f"{name} contains an invalid file_id: {file_id}") from None
    return list(dict.fromkeys(file_ids))


def to_paragraph_id(_name, value):
    """引用选择器只能选到整个分段列表或循环中的单个分段，前者取第一个。"""
    if isinstance(value, list):
        value = value[0]
    if isinstance(value, dict):
        value = value.get("id")
        if is_empty(value):
            raise ToolException("The referenced segment has no id")
    return str(value)


class NodeRetrieval(KnowledgeRetrieval):
    """检索逻辑和返回给智能体的提示与 AI 对话节点一致，另支持图片检索和限定文档。"""

    def __init__(self, *args, document_ids=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.document_ids = document_ids

    def search_knowledge(self, query="", image_list=None, limit=DEFAULT_LIMIT):
        """文本和各图片分别检索，同一分段取最高分。"""
        user_id = self.workflow_params.get("chat_user_id") or self.workflow_params.get("user_id")
        try:
            self.image_inputs = load_image_query_inputs([{"file_id": i} for i in image_list or []], user_id)
        except QueryImageError as e:
            raise ToolException(str(e.message)) from e
        return super().search_knowledge(query, limit=limit)

    def _semantic_query(self, vector, model_id, query, ids, excluded, top_n, similarity):
        if not self.image_inputs:
            return super()._semantic_query(vector, model_id, query, ids, excluded, top_n, similarity)
        if model_id is None:
            return None
        model = get_model_instance_by_model_workspace_id(model_id, self.workspace_id)
        if not model.supports_image_embedding():
            names = ", ".join(knowledge.name for knowledge in self.list_knowledge(ids))
            message = _("The current embedding model does not support image embedding")
            raise ToolException(f"{message}: {names}")
        return vector.hit_test(
            query,
            ids,
            excluded,
            top_n,
            similarity,
            SearchMode.blend,
            model,
            self.image_inputs,
            document_id_list=self.document_ids,
        )

    def _remaining_searches(self):
        # 每次执行都是新的会话，剩余次数没有意义
        return []
