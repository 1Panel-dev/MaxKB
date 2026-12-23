# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： common_serializers.py
@date：2023/11/17 11:00
@desc:
"""

import os
import re
import zipfile
from collections.abc import Iterable
from itertools import chain
from typing import List

import uuid_utils.compat as uuid
from common.config.embedding_config import ModelManage, VectorStore
from common.db.search import native_search
from common.db.sql_execute import update_execute
from common.exception.app_exception import AppApiException, AppUnauthorizedFailed
from common.utils.common import get_file_content
from common.utils.fork import Fork
from common.utils.thread_pool import release_connection_before_wait
from django.db.models import CharField, Q, QuerySet
from django.db.models.functions import Cast
from django.utils.translation import gettext_lazy as _
from knowledge.models import (
    Document,
    DocumentResourceType,
    File,
    FileSourceType,
    Knowledge,
    KnowledgeType,
    KnowledgeWorkflow,
    Paragraph,
    Problem,
    ProblemParagraphMapping,
    State,
)
from knowledge.serializers.document_strategy import DocumentStrategySerializer
from knowledge.services.multimodal_retrieval import enrich_paragraph_sources
from maxkb.conf import PROJECT_DIR
from models_provider.tools import get_llm_model_by_id, get_model, get_model_default_params, get_model_runtime_params
from rest_framework import serializers
from system_manage.models.resource_mapping import ResourceType
from system_manage.services.resource_mapping import (
    get_instance_resource,
    knowledge_instance_field_call_dict,
    save_workflow_mapping,
)


class MetaSerializer(serializers.Serializer):
    class WebMeta(serializers.Serializer):
        source_url = serializers.CharField(required=True, label=_("source url"))
        selector = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("selector"))
        embedding_model_id = serializers.CharField(required=False, allow_null=True)
        doc_strategy = DocumentStrategySerializer(required=False, allow_null=True)

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            source_url = self.data.get("source_url")
            response = Fork(source_url, []).fork()
            if response.status != 200:
                raise AppApiException(500, _("URL error, cannot parse [{source_url}]").format(source_url=source_url))

    class BaseMeta(serializers.Serializer):
        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)


class BatchSerializer(serializers.Serializer):
    id_list = serializers.ListField(required=True, child=serializers.UUIDField(required=True), label=_("id list"))
    resource_type = serializers.ChoiceField(
        required=False,
        default=DocumentResourceType.DOCUMENT,
        choices=DocumentResourceType.choices,
        label=_("resource type"),
    )

    @classmethod
    def scoped_ids(cls, ids, queryset):
        """Lock and verify the complete selection before any dependent cleanup."""
        batch = cls(data={"id_list": ids})
        batch.is_valid(raise_exception=True)
        selected = list(dict.fromkeys(str(value) for value in batch.validated_data["id_list"]))
        matches = queryset.filter(id__in=selected).select_for_update().order_by("id").values_list("id", flat=True)
        if len(matches) != len(selected):
            raise AppUnauthorizedFailed(403, _("No permission to access"))
        return selected

    def is_valid(self, *, model=None, raise_exception=False):
        super().is_valid(raise_exception=True)
        if model is not None:
            id_list = self.data.get("id_list")
            model_list = QuerySet(model).filter(id__in=id_list)
            if len(model_list) != len(id_list):
                model_id_list = [str(m.id) for m in model_list]
                error_id_list = list(filter(lambda row_id: not model_id_list.__contains__(row_id), id_list))
                raise AppApiException(
                    500, _("The following id does not exist: {error_id_list}").format(error_id_list=error_id_list)
                )


class BatchMoveSerializer(BatchSerializer):
    folder_id = serializers.CharField(required=True, label=_("folder id"))


class ProblemParagraphObject:
    def __init__(self, knowledge_id: str, document_id: str, paragraph_id: str, problem_content: str):
        self.knowledge_id = knowledge_id
        self.document_id = document_id
        self.paragraph_id = paragraph_id
        self.problem_content = problem_content


class RelatedQuestionsConfigSerializer(serializers.Serializer):
    model_id = serializers.UUIDField(required=True, label=_("Model id"))
    model_params_setting = serializers.DictField(
        required=False, allow_null=True, default=dict, label=_("Model params setting")
    )
    prompt = serializers.CharField(required=True, trim_whitespace=False, label=_("Prompt word"))

    def for_workspace(self, workspace_id):
        self.is_valid(raise_exception=True)
        data = self.validated_data
        model = get_llm_model_by_id(data["model_id"], workspace_id)
        return {
            **data,
            "model_id": str(model.id),
            "model_params_setting": get_model_runtime_params(model, data["model_params_setting"]),
        }


class GenerateRelatedSerializer(RelatedQuestionsConfigSerializer):
    state_list = serializers.ListField(
        required=False, default=[state.value for state in State], child=serializers.CharField(), label=_("state list")
    )


class ProblemParagraphManage:
    def __init__(self, problem_paragraph_object_list: List[ProblemParagraphObject], knowledge_id):
        self.knowledge_id = knowledge_id
        self.problem_paragraph_object_list = problem_paragraph_object_list

    def to_problem_model_list(self):
        problem_list = [item.problem_content for item in self.problem_paragraph_object_list]
        exists_problem_list = []
        if len(self.problem_paragraph_object_list) > 0:
            # 查询到已存在的问题列表
            exists_problem_list = (
                QuerySet(Problem).filter(knowledge_id=self.knowledge_id, content__in=problem_list).all()
            )
        problem_content_dict = {}
        problem_model_list = [
            or_get(
                exists_problem_list,
                problemParagraphObject.problem_content,
                problemParagraphObject.knowledge_id,
                problemParagraphObject.document_id,
                problemParagraphObject.paragraph_id,
                problem_content_dict,
            )
            for problemParagraphObject in self.problem_paragraph_object_list
        ]

        problem_paragraph_mapping_list = [
            ProblemParagraphMapping(
                id=uuid.uuid7(),
                document_id=document_id,
                problem_id=problem_model.id,
                paragraph_id=paragraph_id,
                knowledge_id=self.knowledge_id,
            )
            for problem_model, document_id, paragraph_id in problem_model_list
        ]

        result = (
            [problem_model for problem_model, is_create in problem_content_dict.values() if is_create],
            problem_paragraph_mapping_list,
        )
        return result


def get_embedding_model_by_knowledge_id_list(knowledge_id_list: List):
    knowledge_list = QuerySet(Knowledge).filter(id__in=knowledge_id_list)
    if len(set([knowledge.embedding_model_id for knowledge in knowledge_list])) > 1:
        raise Exception(_("The knowledge base is inconsistent with the vector model"))
    if len(knowledge_list) == 0:
        raise Exception(_("Knowledge base setting error, please reset the knowledge base"))

    default_params = get_model_default_params(knowledge_list[0].embedding_model)

    return ModelManage.get_model(
        str(knowledge_list[0].embedding_model_id),
        lambda _id: get_model(knowledge_list[0].embedding_model, **{**default_params}),
    )


def get_embedding_model_by_knowledge_id(knowledge_id: str):
    knowledge = QuerySet(Knowledge).select_related("embedding_model").filter(id=knowledge_id).first()
    # 模型配置已随知识库载入，等待模型锁和创建客户端期间无需占用查询连接。
    release_connection_before_wait()
    return get_embedding_model_by_knowledge(knowledge)


def get_embedding_model_by_knowledge(knowledge):
    default_params = get_model_default_params(knowledge.embedding_model)

    return ModelManage.get_model(
        str(knowledge.embedding_model_id), lambda _id: get_model(knowledge.embedding_model, **{**default_params})
    )


def get_embedding_model_id_by_knowledge_id(knowledge_id):
    knowledge = QuerySet(Knowledge).select_related("embedding_model").filter(id=knowledge_id).first()
    return str(knowledge.embedding_model_id)


def get_embedding_model_id_by_knowledge_id_list(knowledge_id_list: List):
    knowledge_list = QuerySet(Knowledge).filter(id__in=knowledge_id_list)
    if len(set([knowledge.embedding_model_id for knowledge in knowledge_list])) > 1:
        raise Exception(_("The knowledge base is inconsistent with the vector model"))
    if len(knowledge_list) == 0:
        raise Exception(_("Knowledge base setting error, please reset the knowledge base"))
    return str(knowledge_list[0].embedding_model_id)


def zip_dir(zip_path, output=None):
    output = output or os.path.basename(zip_path) + ".zip"
    zip = zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED)
    for root, dirs, files in os.walk(zip_path):
        relative_root = "" if root == zip_path else root.replace(zip_path, "") + os.sep
        for filename in files:
            zip.write(os.path.join(root, filename), relative_root + filename)
    zip.close()


def is_valid_uuid(s):
    try:
        uuid.UUID(s)
        return True
    except ValueError:
        return False


def write_image(zip_path: str, paragraph_images: Iterable[list[str]], knowledge_id):
    image_ids = set()
    for image in chain.from_iterable(paragraph_images):
        # Match (./oss/file/<id>) from both image syntax and regular links/HTML src
        src_match = re.search(r'\bsrc=["\'](\./oss/(?:file|image)/[^"\']+)["\']', image)
        paren_match = re.search(r"\(\./oss/(?:file|image)/([^)]+)\)", image)
        if src_match:
            oss_path = src_match.group(1)
            image_id = re.sub(r"^\./oss/(file|image)/", "", oss_path).strip().split(" ")[0]
        elif paren_match:
            image_id = paren_match.group(1).strip().split(" ")[0]
        else:
            continue
        if is_valid_uuid(image_id):
            image_ids.add(image_id)
    if not image_ids:
        return

    # A link in paragraph text is not proof of ownership. Resolve the actual
    # knowledge base for both document and paragraph attachments before reading.
    documents = Document.objects.filter(knowledge_id=knowledge_id).values_list(Cast("id", CharField()), flat=True)
    paragraphs = Paragraph.objects.filter(knowledge_id=knowledge_id, document__knowledge_id=knowledge_id).values_list(
        Cast("id", CharField()), flat=True
    )
    files = File.objects.filter(
        Q(source_type=FileSourceType.KNOWLEDGE, source_id=str(knowledge_id))
        | Q(source_type=FileSourceType.DOCUMENT, source_id__in=documents)
        | Q(source_type=FileSourceType.PARAGRAPH, source_id__in=paragraphs),
        id__in=image_ids,
    )
    for file in files.iterator():
        file_path = os.path.join(zip_path, "oss", "file", str(file.id))
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, "wb") as f:
            f.write(file.get_bytes())


def update_document_char_length(document_id: str):
    update_execute(
        get_file_content(os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "update_document_char_length.sql")),
        (document_id, document_id),
    )


def list_paragraph(paragraph_list: List[str]):
    if paragraph_list is None or len(paragraph_list) == 0:
        return []
    return enrich_paragraph_sources(
        native_search(
            QuerySet(Paragraph).filter(id__in=paragraph_list),
            get_file_content(os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "list_paragraph.sql")),
        )
    )


def or_get(exists_problem_list, content, knowledge_id, document_id, paragraph_id, problem_content_dict):
    if content in problem_content_dict:
        return problem_content_dict.get(content)[0], document_id, paragraph_id
    exists = [row for row in exists_problem_list if row.content == content]
    if len(exists) > 0:
        problem_content_dict[content] = exists[0], False
        return exists[0], document_id, paragraph_id
    else:
        problem = Problem(id=uuid.uuid7(), content=content, knowledge_id=knowledge_id)
        problem_content_dict[content] = problem, True
        return problem, document_id, paragraph_id


def get_knowledge_operation_object(knowledge_id: str):
    knowledge_model = QuerySet(model=Knowledge).filter(id=knowledge_id).first()
    if knowledge_model is not None:
        return {
            "name": knowledge_model.name,
            "desc": knowledge_model.desc,
            "type": knowledge_model.type,
            "create_time": knowledge_model.create_time,
            "update_time": knowledge_model.update_time,
        }
    return {}


def create_knowledge_index(knowledge_id=None, document_id=None):
    if knowledge_id is None and document_id is None:
        raise AppApiException(500, _("Knowledge ID or Document ID must be provided"))

    if knowledge_id is None:
        document = QuerySet(Document).filter(id=document_id).first()
        if document is None:
            return
        knowledge_id = document.knowledge_id
    VectorStore.get_embedding_vector().ensure_knowledge_index(knowledge_id)


def drop_knowledge_index(knowledge_id=None, document_id=None):
    if knowledge_id is None and document_id is None:
        raise AppApiException(500, _("Knowledge ID or Document ID must be provided"))

    if knowledge_id is None:
        document = QuerySet(Document).filter(id=document_id).first()
        knowledge_id = document.knowledge_id
    VectorStore.get_embedding_vector().drop_knowledge_index(knowledge_id)


def update_resource_mapping_by_knowledge(knowledge_id: str):
    knowledge = QuerySet(Knowledge).filter(id=knowledge_id).first()
    instance_mapping = get_instance_resource(
        knowledge, ResourceType.KNOWLEDGE, str(knowledge.id), knowledge_instance_field_call_dict
    )
    if knowledge.type == KnowledgeType.WORKFLOW:
        knowledge_workflow = (
            QuerySet(KnowledgeWorkflow).filter(knowledge_id=knowledge_id).order_by("-create_time")[0:1].first()
        )
        if knowledge_workflow:
            # 知识库工作流的默认模型（default_model_setting 中的 model_id），与智能体一致
            instance_mapping += get_instance_resource(
                knowledge_workflow,
                ResourceType.KNOWLEDGE,
                str(knowledge_id),
                {
                    "MODEL": [
                        lambda instance: [
                            item.get("model_id")
                            for item in (instance.default_model_setting or {}).values()
                            if item and isinstance(item, dict) and item.get("model_id")
                        ]
                    ]
                },
            )
            save_workflow_mapping(
                knowledge_workflow.work_flow, ResourceType.KNOWLEDGE, str(knowledge_id), instance_mapping
            )
            return
    else:
        save_workflow_mapping({}, ResourceType.KNOWLEDGE, str(knowledge_id), instance_mapping)
