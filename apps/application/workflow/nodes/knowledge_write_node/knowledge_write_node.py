# coding=utf-8
"""
@project: MaxKB
@Author:  虎虎虎
@file:    knowledge_write_node.py
@date:    2026/9/11
@desc:    知识库写入节点：把上游产出的文档/段落写入知识库并触发向量化
"""

from functools import reduce
from typing import Any, Dict, List

import uuid_utils.compat as uuid
from django.db import transaction
from django.db.models import QuerySet
from django.db.models.aggregates import Max
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.workflow.common import WorkflowType
from application.workflow.i_node import INode
from common.chunk import text_to_chunk
from common.utils.common import bulk_create_in_batches, filter_special_character
from knowledge.models import (
    ContentOrigin,
    Document,
    DocumentResourceType,
    DocumentTag,
    KnowledgeType,
    Paragraph,
    Problem,
    ProblemParagraphMapping,
    Tag,
)
from knowledge.serializers.common import ProblemParagraphManage, ProblemParagraphObject
from knowledge.serializers.document import DocumentNameField, DocumentSerializers
from knowledge.serializers.document_strategy import DocumentStrategySerializer
from knowledge.services.document_name import imported_document_name
from knowledge.services.document_strategy import (
    document_source_hash,
    normalize_document_strategy,
    strategy_hashes,
)
from knowledge.services.incremental_sync import prepare_remote_paragraphs
from knowledge.services.paragraph_assets import defer_visual_assets, sync_paragraph_assets
from knowledge.services.workflow_sync_source import DOCUMENT_IDENTITY_FIELDS


class ParagraphInstanceSerializer(serializers.Serializer):
    content = serializers.CharField(
        required=True, label=_("content"), max_length=102400, min_length=1, allow_null=True, allow_blank=True
    )
    title = serializers.CharField(
        required=False, max_length=256, label=_("section title"), allow_null=True, allow_blank=True
    )
    problem_list = serializers.ListField(required=False, child=serializers.CharField(required=False, allow_blank=True))
    is_active = serializers.BooleanField(required=False, label=_("Is active"))
    chunks = serializers.ListField(required=False, child=serializers.CharField(required=True))


class TagInstanceSerializer(serializers.Serializer):
    key = serializers.CharField(required=True, max_length=64, label=_("Tag Key"))
    value = serializers.CharField(required=True, max_length=128, label=_("Tag Value"))


class KnowledgeWriteParamSerializer(serializers.Serializer):
    name = DocumentNameField(required=True, max_length=None)
    meta = serializers.DictField(required=False)
    tags = serializers.ListField(required=False, label=_("Tags"), child=TagInstanceSerializer())
    paragraphs = ParagraphInstanceSerializer(required=False, many=True, allow_null=True)
    source_file_id = serializers.UUIDField(required=False, allow_null=True)
    user_id = serializers.UUIDField(required=False, allow_null=True)
    doc_strategy = DocumentStrategySerializer(required=False, allow_null=True)

    def validate(self, attrs):
        name = attrs["name"]
        if len(name) > Document.NAME_MAX_LENGTH:
            attrs["name"] = imported_document_name(name)
            # Custom nodes can supply name-based questions without going through the split node.
            original_question = name.strip()
            for paragraph in attrs.get("paragraphs") or []:
                if "problem_list" in paragraph:
                    paragraph["problem_list"] = [
                        attrs["name"] if question == original_question else question
                        for question in paragraph["problem_list"]
                    ]
        return attrs


class KnowledgeWriteNodeParamSerializer(serializers.Serializer):
    document_list = serializers.ListField(
        required=True, child=serializers.CharField(required=True), allow_null=True, label=_("document list")
    )


def convert_uuid_to_str(obj):
    if isinstance(obj, dict):
        return {k: convert_uuid_to_str(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_uuid_to_str(i) for i in obj]
    elif isinstance(obj, uuid.UUID):
        return str(obj)
    else:
        return obj


def get_paragraph_problem_model(knowledge_id: str, document_id: str, instance: Dict):
    content = filter_special_character(instance.get("content"))
    paragraph = Paragraph(
        id=uuid.uuid7(),
        document_id=document_id,
        content=content,
        knowledge_id=knowledge_id,
        title=instance.get("title") if "title" in instance else "",
        chunks=[
            filter_special_character(c)
            for c in (
                instance.get("chunks")
                if "chunks" in instance
                else text_to_chunk(content, instance.get("child_length", 256))
            )
        ],
        origin=instance.get("origin", ContentOrigin.SYNCED),
        source_key=instance.get("source_key", ""),
        source_hash=instance.get("source_hash", ""),
        source_snapshot=instance.get("source_snapshot")
        or {
            "title": instance.get("title") or "",
            "content": content,
        },
        source_updated_at=instance.get("source_updated_at"),
    )

    problem_paragraph_object_list = [
        ProblemParagraphObject(knowledge_id, document_id, str(paragraph.id), problem)
        for problem in (instance.get("problem_list") if "problem_list" in instance else [])
    ]

    return {
        "paragraph": paragraph,
        "problem_paragraph_object_list": problem_paragraph_object_list,
    }


def get_paragraph_model(document_model, paragraph_list: List):
    knowledge_id = document_model.knowledge_id
    paragraph_model_dict_list = [
        get_paragraph_problem_model(knowledge_id, document_model.id, paragraph) for paragraph in paragraph_list
    ]

    paragraph_model_list = []
    problem_paragraph_object_list = []
    for paragraphs in paragraph_model_dict_list:
        paragraph = paragraphs.get("paragraph")
        for problem_model in paragraphs.get("problem_paragraph_object_list"):
            problem_paragraph_object_list.append(problem_model)
        paragraph_model_list.append(paragraph)

    return {
        "document": document_model,
        "paragraph_model_list": paragraph_model_list,
        "problem_paragraph_object_list": problem_paragraph_object_list,
    }


def get_document_paragraph_model(knowledge_id: str, instance: Dict):
    source_meta = {"source_file_id": instance.get("source_file_id")} if instance.get("source_file_id") else {}
    meta = {**instance.get("meta"), **source_meta} if instance.get("meta") is not None else source_meta
    meta = {**convert_uuid_to_str(meta), "allow_download": True}

    strategy = normalize_document_strategy(instance.get("doc_strategy"))
    normalized_paragraphs = prepare_remote_paragraphs(
        [
            {
                **paragraph,
                "content": filter_special_character(paragraph.get("content")),
                "origin": ContentOrigin.SYNCED,
                "child_length": strategy["split"]["child_length"],
            }
            for paragraph in instance.get("paragraphs", [])
        ]
    )
    document_model = Document(
        **{
            "knowledge_id": knowledge_id,
            "id": uuid.uuid7(),
            "name": instance.get("name"),
            "char_length": reduce(lambda x, y: x + y, [len(p.get("content")) for p in normalized_paragraphs], 0),
            "meta": meta,
            "type": instance.get("type") if instance.get("type") is not None else KnowledgeType.WORKFLOW,
            "resource_type": DocumentResourceType.DOCUMENT,
            "doc_strategy": strategy,
            "source_hash": document_source_hash(normalized_paragraphs),
            "user_id": instance.get("user_id"),
            **strategy_hashes(strategy),
        }
    )

    return get_paragraph_model(document_model, normalized_paragraphs)


def save_knowledge_tags(knowledge_id: str, tags: List[Dict[str, Any]]):
    existed_tags_dict = {
        (key, value): str(tag_id)
        for key, value, tag_id in QuerySet(Tag).filter(knowledge_id=knowledge_id).values_list("key", "value", "id")
    }

    tag_model_list = []
    new_tag_dict = {}
    for tag in tags:
        key = tag.get("key")
        value = tag.get("value")

        if (key, value) not in existed_tags_dict:
            tag_model = Tag(id=uuid.uuid7(), knowledge_id=knowledge_id, key=key, value=value)
            tag_model_list.append(tag_model)
            new_tag_dict[(key, value)] = str(tag_model.id)

    if tag_model_list:
        Tag.objects.bulk_create(tag_model_list)

    all_tag_dict = {**existed_tags_dict, **new_tag_dict}

    return all_tag_dict, new_tag_dict


def batch_add_document_tag(document_tag_map: Dict[str, List[str]]):
    """
    批量添加文档-标签关联
    document_tag_map: {document_id: [tag_id1, tag_id2, ...]}
    """
    all_document_ids = list(document_tag_map.keys())
    all_tag_ids = list(set(tag_id for tag_ids in document_tag_map.values() for tag_id in tag_ids))

    # 查询已存在的文档-标签关联
    existed_relations = set(
        QuerySet(DocumentTag)
        .filter(document_id__in=all_document_ids, tag_id__in=all_tag_ids)
        .values_list("document_id", "tag_id")
    )

    new_relations = [
        DocumentTag(
            id=uuid.uuid7(),
            document_id=doc_id,
            tag_id=tag_id,
        )
        for doc_id, tag_ids in document_tag_map.items()
        for tag_id in tag_ids
        if (doc_id, tag_id) not in existed_relations
    ]

    if new_relations:
        QuerySet(DocumentTag).bulk_create(new_relations)


class KnowledgeWriteNode(INode):
    serializer_class = KnowledgeWriteNodeParamSerializer
    supported_workflow_type_list = [WorkflowType.KNOWLEDGE]
    type = "knowledge-write-node"

    @transaction.atomic
    def save(self, document_list, user_id):
        serializer = KnowledgeWriteParamSerializer(data=document_list, many=True)
        serializer.is_valid(raise_exception=True)
        document_list = serializer.data

        workflow_params = self.get_workflow_parameters()
        knowledge_id = workflow_params.get("knowledge_id")
        workspace_id = workflow_params.get("workspace_id")
        workflow_source = workflow_params.get("workflow_source") or {}
        sync_log_id = workflow_params.get("sync_log_id")
        for document in document_list:
            meta = {**workflow_source, **(document.get("meta") or {})}
            # Execution ownership comes from the engine, never from upstream document content.
            if workflow_source.get("source_scope"):
                meta["source_scope"] = workflow_source["source_scope"]
            meta["workflow_action_id"] = str(workflow_params["knowledge_action_id"])
            if sync_log_id:
                if not any(str(meta.get(field) or "").strip() for field in DOCUMENT_IDENTITY_FIELDS):
                    raise serializers.ValidationError(
                        "Scheduled workflow documents require a stable source key, token or URL"
                    )
                meta["workflow_sync_log_id"] = str(sync_log_id)
            else:
                meta.pop("workflow_sync_log_id", None)
            document["meta"] = meta

        document_model_list = []
        paragraph_model_list = []
        problem_paragraph_object_list = []
        # 文档标签映射关系
        document_tags_map = {}
        knowledge_tag_dict = {}

        validated_sources = set()
        for document in document_list:
            document["user_id"] = user_id
            document_paragraph_dict_model = get_document_paragraph_model(knowledge_id, document)
            document_instance = document_paragraph_dict_model.get("document")
            linked_file_id = DocumentSerializers.Batch.link_file(
                document.get("source_file_id"), document_instance.id, knowledge_id, user_id, validated_sources
            )
            if linked_file_id is not None:
                document_instance.meta["source_file_id"] = str(linked_file_id)
            document_model_list.append(document_instance)
            # 收集标签
            single_document_tag_list = document.get("tags", [])
            # 去重传入的标签
            for tag in single_document_tag_list:
                tag_key = (tag["key"], tag["value"])
                if tag_key not in knowledge_tag_dict:
                    knowledge_tag_dict[tag_key] = tag

            if single_document_tag_list:
                document_tags_map[str(document_instance.id)] = single_document_tag_list

            for paragraph in document_paragraph_dict_model.get("paragraph_model_list"):
                paragraph_model_list.append(paragraph)
            for problem_paragraph_object in document_paragraph_dict_model.get("problem_paragraph_object_list"):
                problem_paragraph_object_list.append(problem_paragraph_object)
        knowledge_tag_list = list(knowledge_tag_dict.values())
        # 保存所有文档中含有的标签到知识库
        if knowledge_tag_list:
            all_tag_dict, new_tag_dict = save_knowledge_tags(knowledge_id, knowledge_tag_list)
            # 构建文档-标签ID映射
            document_tag_id_map = {}
            # 为每个文档添加其对应的标签
            for doc_id, doc_tags in document_tags_map.items():
                doc_tag_ids = [
                    all_tag_dict[(tag.get("key"), tag.get("value"))]
                    for tag in doc_tags
                    if (tag.get("key"), tag.get("value")) in all_tag_dict
                ]
                if doc_tag_ids:
                    document_tag_id_map[doc_id] = doc_tag_ids
            if document_tag_id_map:
                batch_add_document_tag(document_tag_id_map)

        problem_model_list, problem_paragraph_mapping_list = ProblemParagraphManage(
            problem_paragraph_object_list, knowledge_id
        ).to_problem_model_list()

        QuerySet(Document).bulk_create(document_model_list) if len(document_model_list) > 0 else None

        if len(paragraph_model_list) > 0:
            for document in document_model_list:
                max_position = (
                    Paragraph.objects.filter(document_id=document.id).aggregate(max_position=Max("position"))[
                        "max_position"
                    ]
                    or 0
                )
                sub_list = [p for p in paragraph_model_list if p.document_id == document.id]
                for i, paragraph in enumerate(sub_list):
                    paragraph.position = max_position + i + 1
                QuerySet(Paragraph).bulk_create(sub_list if len(sub_list) > 0 else [])

        bulk_create_in_batches(Problem, problem_model_list, batch_size=1000)

        bulk_create_in_batches(ProblemParagraphMapping, problem_paragraph_mapping_list, batch_size=1000)

        for document in document_model_list:
            assets = sync_paragraph_assets(
                [p for p in paragraph_model_list if p.document_id == document.id], document.visual_strategy_hash
            )
            defer_visual_assets(assets, document.doc_strategy)

        return document_model_list, knowledge_id, workspace_id

    @staticmethod
    def post_embedding(document_model_list, knowledge_id, workspace_id):
        for document in document_model_list:
            DocumentSerializers.Operate(
                data={"knowledge_id": knowledge_id, "document_id": document.id, "workspace_id": workspace_id}
            ).refresh()

    def execute(self):
        node_params = self.get_parameters()
        workflow_params = self.get_workflow_parameters()
        document_reference = node_params.get("document_list") or []
        documents = (
            self.workflow_manage.get_reference_field(document_reference[0], document_reference[1:])
            if document_reference
            else []
        )
        user_id = workflow_params.get("user_id")

        document_model_list, knowledge_id, workspace_id = self.save(documents, user_id)
        # Sync outputs are snapshots that may be merged or discarded at completion.
        # The finalizer schedules embeddings only for the retained documents/paragraphs.
        if not workflow_params.get("sync_log_id") and not workflow_params.get("workflow_sync_document"):
            self.post_embedding(document_model_list, knowledge_id, workspace_id)

        write_content_list = [
            {
                "name": document_model.name,
                "paragraphs": [
                    {
                        "title": p.get("title"),
                        "content": p.get("content"),
                    }
                    for p in document.get("paragraphs", [])[:5]
                ],
            }
            for document, document_model in zip(documents, document_model_list)
        ]
        self.data["write_content"] = write_content_list

    def get_details(self, index: int = 0, position: dict = None, old_details: dict = None, **kwargs):
        details = super().get_details(index, position, old_details, **kwargs)
        details.update(
            {
                "write_content": self.data.get("write_content"),
            }
        )
        return details
