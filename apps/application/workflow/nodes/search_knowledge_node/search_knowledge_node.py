# coding=utf-8
"""
@project: MaxKB
@Author：虎虎虎
@file： search_knowledge_node.py
@date：2026/7/2 10:00
@desc:
"""

import json
import os
import re
from typing import List, Dict

from django.core import validators
from django.db import connection
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.workflow.common import WorkflowType
from application.workflow.i_node import INode
from common.config.embedding_config import VectorStore
from common.db.search import native_search
from common.encoder.encoder import SystemEncoder
from common.exception.app_exception import AppApiException
from common.utils.common import flat_map, get_file_content, parse_md_image
from common.utils.shared_resource_auth import filter_authorized_ids
from knowledge.models import Document, DocumentResourceType, Paragraph, Knowledge, SearchMode, SourceType
from knowledge.services.multimodal_retrieval import enrich_paragraph_sources, get_hit_asset_map, load_image_query_inputs
from knowledge.services.retrieval_stats import get_recall_tracker, record_recall_safely
from knowledge.services.retrieval_access import filter_workflow_knowledge
from maxkb.conf import PROJECT_DIR
from models_provider.tools import get_model_instance_by_model_workspace_id


class DatasetSettingSerializer(serializers.Serializer):
    top_n = serializers.IntegerField(required=True, label=_("Reference segment number"))
    similarity = serializers.FloatField(required=True, max_value=2, min_value=0, label=_("similarity"))
    search_mode = serializers.CharField(
        required=True,
        validators=[
            validators.RegexValidator(
                regex=re.compile("^embedding|keywords|blend$"),
                message=_("The type only supports embedding|keywords|blend"),
                code=500,
            )
        ],
        label=_("Retrieval Mode"),
    )
    max_paragraph_char_number = serializers.IntegerField(
        required=True, label=_("Maximum number of words in a quoted segment")
    )


class SearchKnowledgeNodeSerializer(serializers.Serializer):
    knowledge_id_list = serializers.ListField(
        required=True, child=serializers.UUIDField(required=True), label=_("Dataset id list")
    )
    knowledge_setting = DatasetSettingSerializer(required=True)
    question_reference_address = serializers.ListField(required=True)
    image_list = serializers.ListField(required=False, child=serializers.CharField(), default=list)
    show_knowledge = serializers.BooleanField(
        required=True, label=_("The results are displayed in the knowledge sources")
    )
    search_scope_type = serializers.ChoiceField(
        required=False,
        choices=["custom", "referencing"],
        label=_("search scope type"),
        allow_null=True,
        default="custom",
    )
    search_scope_source = serializers.ChoiceField(
        required=False, choices=["document", "knowledge"], label=_("search scope variable type"), default="knowledge"
    )
    search_scope_reference = serializers.ListField(required=False, label=_("search scope variable"), default=list)


def _get_paragraph_list(chat_record, node_id):
    return flat_map(
        [
            chat_record.details[key].get("paragraph_list", [])
            for key in chat_record.details
            if (chat_record.details[key].get("type", "") == "search-dataset-node")
            and chat_record.details[key].get("paragraph_list", []) is not None
            and key == node_id
        ]
    )


def _get_embedding_id(dataset_id_list):
    dataset_list = QuerySet(Knowledge).filter(id__in=dataset_id_list)
    if len(set([dataset.embedding_model_id for dataset in dataset_list])) > 1:
        raise Exception("关联知识库的向量模型不一致，无法召回分段。")
    if len(dataset_list) == 0:
        raise Exception("知识库设置错误,请重新设置知识库")
    return dataset_list[0].embedding_model_id


def _reset_title(title):
    if title is None or len(title.strip()) == 0:
        return ""
    else:
        return f"#### {title}\n"


def _reset_meta(meta):
    if not meta.get("allow_download", False):
        return {"allow_download": False}
    return meta


def _asset_retrieval_text(asset: Dict | None) -> str:
    if not asset:
        return ""
    return "\n".join(
        str(value).strip()
        for value in (asset.get("caption"), asset.get("ocr_text"), asset.get("description"))
        if value and str(value).strip()
    )


def _reset_paragraph(paragraph: Dict, embedding_list: List, hit_asset_map: Dict = None):
    filter_embedding_list = [
        embedding for embedding in embedding_list if str(embedding.get("paragraph_id")) == str(paragraph.get("id"))
    ]
    if filter_embedding_list is not None and len(filter_embedding_list) > 0:
        find_embedding = filter_embedding_list[-1]
        source_id = find_embedding.get("source_id")
        source_type = find_embedding.get("source_type")
        is_image_hit = str(source_type) == str(SourceType.IMAGE.value)
        embedding_meta = find_embedding.get("meta") or {}
        hit_unit_type = embedding_meta.get("unit_type") or ("image" if is_image_hit else "text")
        hit_asset = (hit_asset_map or {}).get(str(source_id)) if is_image_hit else None
        asset_text = _asset_retrieval_text(hit_asset)
        retrieval_content = "\n".join(value for value in (paragraph.get("content") or "", asset_text) if value)
        result = {
            **paragraph,
            "similarity": find_embedding.get("similarity"),
            "comprehensive_score": find_embedding.get("comprehensive_score"),
            "source_id": source_id,
            "source_type": source_type,
            "hit_unit_type": hit_unit_type,
            "query_unit_type": find_embedding.get("query_unit_type"),
            "query_unit_index": find_embedding.get("query_unit_index"),
            "hit_asset": hit_asset,
            "retrieval_content": retrieval_content,
            "is_hit_handling_method": find_embedding.get("similarity") > paragraph.get("directly_return_similarity")
            and paragraph.get("hit_handling_method") == "directly_return",
            "id": str(paragraph.get("id")),
            "knowledge_id": str(paragraph.get("knowledge_id")),
            "document_id": str(paragraph.get("document_id")),
            "meta": _reset_meta(paragraph.get("meta")),
        }
        # Normalize all ORM fields and nested metadata before storing the workflow context.
        return json.loads(json.dumps(result, cls=SystemEncoder))


def _get_recalled_image_list(paragraph_list: List[Dict]) -> List[Dict]:
    image_list = []
    seen_file_ids = set()
    for paragraph in paragraph_list:
        hit_asset = paragraph.get("hit_asset")
        if not hit_asset:
            continue
        file_id = str(hit_asset.get("file_id") or "")
        if not file_id or file_id in seen_file_ids:
            continue
        seen_file_ids.add(file_id)
        image_list.append(hit_asset)
    return image_list


def _get_result_content(paragraph: Dict) -> str:
    """Keep recalled images in Markdown outputs consumed by reply and prompt nodes."""
    content = paragraph.get("retrieval_content", paragraph.get("content")) or ""
    file_id = (
        paragraph.get("document_image_id")
        if paragraph.get("document_resource_type") == DocumentResourceType.IMAGE
        else None
    ) or (paragraph.get("hit_asset") or {}).get("file_id")
    if not file_id or any(str(file_id) in image for image in parse_md_image(content)):
        return content
    return f"![](./oss/file/{file_id})\n\n{content}"


def _record_recalled_items(embedding_list: List[Dict], paragraph_list: List[Dict], workflow_manage, debug=False):
    if debug:
        return
    recalled_paragraph_ids = {str(paragraph.get("id")) for paragraph in paragraph_list}
    recalled_items = [
        embedding for embedding in embedding_list if str(embedding.get("paragraph_id")) in recalled_paragraph_ids
    ]
    record_recall_safely(recalled_items, tracker=get_recall_tracker(workflow_manage))


def _list_paragraph(embedding_list: List, vector, knowledge_ids=None, document_ids=None):
    paragraph_id_list = [row.get("paragraph_id") for row in embedding_list]
    if paragraph_id_list is None or len(paragraph_id_list) == 0:
        return []
    query = QuerySet(Paragraph).filter(id__in=paragraph_id_list)
    if knowledge_ids is not None:
        query = query.filter(
            knowledge_id__in=knowledge_ids,
            is_active=True,
            document_id__in=QuerySet(Document).filter(knowledge_id__in=knowledge_ids, is_active=True).values("id"),
        )
    if document_ids is not None:
        query = query.filter(document_id__in=document_ids)
    paragraph_list = native_search(
        query,
        get_file_content(
            os.path.join(PROJECT_DIR, "apps", "application", "sql", "list_knowledge_paragraph_by_paragraph_id.sql")
        ),
        with_table_name=True,
    )
    if knowledge_ids is None and len(paragraph_list) != len(paragraph_id_list):
        exist_paragraph_list = [row.get("id") for row in paragraph_list]
        for paragraph_id in paragraph_id_list:
            if paragraph_id not in exist_paragraph_list:
                vector.delete_by_paragraph_id(paragraph_id)
    return enrich_paragraph_sources(paragraph_list)


class SearchKnowledgeNode(INode):
    serializer_class = SearchKnowledgeNodeSerializer
    supported_workflow_type_list = [WorkflowType.APPLICATION, WorkflowType.TOOL]
    type = "search-knowledge-node"

    def execute(self):
        node_params = self.get_parameters()
        workflow_params = self.get_workflow_parameters()

        knowledge_id_list = node_params.get("knowledge_id_list", [])
        knowledge_setting = node_params.get("knowledge_setting", {})
        question_reference_address = node_params.get("question_reference_address", [])
        show_knowledge = node_params.get("show_knowledge", False)
        search_scope_type = node_params.get("search_scope_type", "custom")
        search_scope_source = node_params.get("search_scope_source", "knowledge")
        search_scope_reference = node_params.get("search_scope_reference", [])

        question = str(
            self.workflow_manage.get_reference_field(question_reference_address[0], question_reference_address[1:])
        )
        image_items = self._get_reference_content(node_params.get("image_list", [])) or []

        exclude_paragraph_id_list = []
        if workflow_params.get("re_chat", False):
            history_chat_record = workflow_params.get("history_chat_record", [])
            paragraph_id_list = [
                p.get("id")
                for p in flat_map(
                    [
                        _get_paragraph_list(chat_record, self.get_node_id())
                        for chat_record in history_chat_record
                        if chat_record.problem_text == question
                    ]
                )
            ]
            exclude_paragraph_id_list = list(set(paragraph_id_list))

        self.data["question"] = question
        self.data["query_image_list"] = image_items
        self.data["show_knowledge"] = show_knowledge

        document_id_list = None
        if search_scope_type == "referencing":
            if search_scope_source == "knowledge":
                knowledge_id_list = self._get_reference_content(search_scope_reference)
            else:
                document_id_list = self._get_reference_content(search_scope_reference)
                knowledge_id_list = [
                    str(k)
                    for k in QuerySet(Document)
                    .filter(id__in=document_id_list)
                    .values_list("knowledge_id", flat=True)
                    .distinct()
                ]

        workspace_id = workflow_params.get("workspace_id")
        knowledge_id_list = filter_authorized_ids("knowledge", knowledge_id_list, workspace_id)
        knowledge_id_list = filter_workflow_knowledge(knowledge_id_list, workflow_params)

        if len(knowledge_id_list) == 0 or document_id_list == []:
            self._write_empty_result(question)
            return

        search_mode = SearchMode(knowledge_setting.get("search_mode"))
        self._check_cancelled()
        embedding_model = None
        if search_mode != SearchMode.keywords:
            embedding_model = get_model_instance_by_model_workspace_id(
                _get_embedding_id(knowledge_id_list), workspace_id
            )
        vector = VectorStore.get_embedding_vector()

        exclude_document_id_list = [
            str(document.id)
            for document in QuerySet(Document).filter(knowledge_id__in=knowledge_id_list, is_active=False)
        ]

        self._check_cancelled()
        if image_items:
            if not isinstance(image_items, list) or any(
                not isinstance(image, dict) or not image.get("file_id") for image in image_items
            ):
                raise AppApiException(500, _("Search images must reference a list of uploaded image files"))
            if search_mode == SearchMode.keywords:
                raise AppApiException(500, _("Image queries only support embedding or blend search"))
            if not embedding_model.supports_image_embedding():
                raise AppApiException(500, _("The current embedding model does not support image embedding"))
            image_inputs = load_image_query_inputs(
                image_items, workflow_params.get("chat_user_id") or workflow_params.get("user_id")
            )
            embedding_list = vector.hit_test(
                question,
                knowledge_id_list,
                exclude_document_id_list,
                knowledge_setting.get("top_n"),
                knowledge_setting.get("similarity"),
                search_mode,
                embedding_model,
                image_inputs,
                document_id_list=document_id_list,
                exclude_paragraph_id_list=exclude_paragraph_id_list,
            )
        else:
            embedding_list = vector.query(
                question,
                [] if search_mode == SearchMode.keywords else embedding_model.embed_query(question),
                knowledge_id_list,
                document_id_list,
                exclude_document_id_list,
                exclude_paragraph_id_list,
                True,
                knowledge_setting.get("top_n"),
                knowledge_setting.get("similarity"),
                search_mode,
            )

        connection.close()

        if embedding_list is None:
            self._write_empty_result(question)
            return

        knowledge_id_list = filter_workflow_knowledge(knowledge_id_list, workflow_params)
        paragraph_list = _list_paragraph(embedding_list, vector, knowledge_id_list, document_id_list)
        hit_asset_map = get_hit_asset_map(embedding_list)
        result = [
            reset_paragraph
            for paragraph in paragraph_list
            if (reset_paragraph := _reset_paragraph(paragraph, embedding_list, hit_asset_map)) is not None
        ]
        result = sorted(result, key=lambda p: p.get("similarity"), reverse=True)
        image_list = _get_recalled_image_list(result)

        _record_recalled_items(embedding_list, result, self.workflow_manage, workflow_params.get("debug", False))

        self.write_context("paragraph_list", result)
        self.data["image_list"] = image_list
        self.write_context("is_hit_handling_method_list", [row for row in result if row.get("is_hit_handling_method")])
        self.write_context(
            "data",
            "\n".join(
                [f"{_reset_title(paragraph.get('title', ''))}{_get_result_content(paragraph)}" for paragraph in result]
            )[0 : knowledge_setting.get("max_paragraph_char_number", 5000)],
        )
        self.write_context(
            "directly_return",
            "\n".join(
                [_get_result_content(paragraph) for paragraph in result if paragraph.get("is_hit_handling_method")]
            ),
        )

    def _write_empty_result(self, question):
        self.write_context("paragraph_list", [])
        self.data["image_list"] = []
        self.write_context("is_hit_handling_method_list", [])
        self.write_context("data", "")
        self.write_context("directly_return", "")
        self.data["question"] = question

    def _get_reference_content(self, fields: List[str]):
        if fields:
            return self.workflow_manage.get_reference_field(fields[0], fields[1:])
        return None

    def get_details(self, index: int = 0, position: dict = None, old_details: dict = None, **kwargs):
        details = super().get_details(index, position, old_details, **kwargs)
        details.update(
            {
                "question": self.data.get("question"),
                "query_image_list": self.data.get("query_image_list"),
                "paragraph_list": self.get_context("paragraph_list"),
                "image_list": self.data.get("image_list"),
                "data": self.get_context("data"),
                "show_knowledge": self.data.get("show_knowledge"),
            }
        )
        return details
