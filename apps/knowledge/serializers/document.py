import io
import json
import os
import re
import traceback
from collections import defaultdict
from contextlib import ExitStack
from functools import partial, reduce
from tempfile import TemporaryDirectory
from typing import Dict, List

import openpyxl
import uuid_utils.compat as uuid
from celery_once import AlreadyQueued
from common.db.search import get_dynamics_model, native_page_search, native_search
from common.event.common import work_thread_pool
from common.event.listener_manage import ListenerManagement
from common.exception.app_exception import AppApiException
from common.field.common import UploadedFileField
from common.handle.impl.qa.csv_parse_qa_handle import CsvParseQAHandle
from common.handle.impl.qa.md_parse_qa_handle import MarkdownParseQAHandle
from common.handle.impl.qa.xls_parse_qa_handle import XlsParseQAHandle
from common.handle.impl.qa.xlsx_parse_qa_handle import XlsxParseQAHandle
from common.handle.impl.qa.zip_parse_qa_handle import ZipParseQAHandle
from common.handle.impl.table.csv_parse_table_handle import CsvParseTableHandle
from common.handle.impl.table.xls_parse_table_handle import XlsParseTableHandle
from common.handle.impl.table.xlsx_parse_table_handle import XlsxParseTableHandle
from common.handle.impl.text.csv_split_handle import CsvSplitHandle
from common.handle.impl.text.doc_split_handle import DocSplitHandle
from common.handle.impl.text.html_split_handle import HTMLSplitHandle
from common.handle.impl.text.pdf_split_handle import PdfSplitHandle
from common.handle.impl.text.text_split_handle import TextSplitHandle
from common.handle.impl.text.xls_split_handle import XlsSplitHandle
from common.handle.impl.text.xlsx_split_handle import XlsxSplitHandle
from common.handle.impl.text.zip_split_handle import ZipSplitHandle
from common.utils.common import bulk_create_in_batches, get_file_content, parse_file_link, parse_image, post
from common.utils.file_reference import validate_knowledge_source_file
from common.utils.fork import Fork
from common.utils.logger import maxkb_logger
from common.utils.split_model import flat_map
from django.contrib.postgres.fields import JSONField
from django.core import validators
from django.core.files.base import ContentFile
from django.db import models, transaction
from django.db.models import F, Func, QuerySet, Value
from django.db.models.aggregates import Max
from django.db.models.functions import Coalesce, NullIf, Reverse, Substr
from django.db.models.query_utils import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import get_language, gettext
from django.utils.translation import gettext_lazy as _
from knowledge.models import (
    AssetProcessStatus,
    ContentOrigin,
    Document,
    DocumentResourceType,
    DocumentTag,
    File,
    FileSourceType,
    Knowledge,
    KnowledgeType,
    LocalState,
    Paragraph,
    ParagraphAsset,
    Problem,
    ProblemParagraphMapping,
    State,
    SyncState,
    Tag,
    TaskType,
)
from knowledge.serializers.common import (
    BatchSerializer,
    MetaSerializer,
    ProblemParagraphManage,
    ProblemParagraphObject,
    RelatedQuestionsConfigSerializer,
    get_embedding_model_id_by_knowledge_id,
    update_document_char_length,
    write_image,
    zip_dir,
)
from knowledge.serializers.document_strategy import (
    DocumentStrategySerializer,
    DocumentSyncStrategySerializer,
    WebSourceURLField,
)
from knowledge.serializers.paragraph import (
    ParagraphInstanceSerializer,
    ParagraphSerializers,
)
from knowledge.serializers.tag import TagSerializers
from knowledge.services import validate_knowledge_file_size
from knowledge.services.document_cleanup import delete_document_data, delete_synced_paragraph_data
from knowledge.services.document_import import IMPORT_BATCH_SIZE, submit_document_import
from knowledge.services.document_name import imported_document_name
from knowledge.services.document_strategy import (
    document_source_hash,
    normalize_document_strategy,
    normalize_file_document_strategy,
    parse_web_content,
    strategy_hashes,
)
from knowledge.services.embedding_recovery import EMBEDDING_GENERATION
from knowledge.services.incremental_sync import IncrementalDocumentSync, prepare_remote_paragraphs
from knowledge.services.workflow_document_sync import is_workflow_web_document, sync_workflow_web_document
from knowledge.services.paragraph_assets import defer_visual_assets, sync_paragraph_assets
from knowledge.services.paragraph_files import bind_paragraph_image_files, detach_shared_paragraph_images
from knowledge.task.embedding import (
    delete_embedding_by_paragraph_ids,
    embedding_by_document,
    embedding_by_document_list,
    embedding_by_paragraph_list,
    tokenize_by_document,
    update_embedding_knowledge_id,
)
from knowledge.task.generate import fail_generation_dispatch, generate_related_by_document_id
from knowledge.web_assets import internalize_web_images
from maxkb.const import PROJECT_DIR
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from ops import celery_app
from oss.serializers.file import FileSerializer
from rest_framework import serializers


def _enqueue_sync_embedding(task, task_args, document_id, paragraph_ids=None):
    """Queue committed sync content without turning a broker failure into a false rollback."""
    try:
        task.delay(*task_args)
    except AlreadyQueued:
        return
    except Exception:
        maxkb_logger.exception(f"Failed to queue embedding for synchronized document: {document_id}")
        ListenerManagement.update_status(QuerySet(Document).filter(id=document_id), TaskType.EMBEDDING, State.FAILURE)
        paragraphs = QuerySet(Paragraph).filter(document_id=document_id)
        if paragraph_ids is not None:
            paragraphs = paragraphs.filter(id__in=paragraph_ids)
        ListenerManagement.update_status(paragraphs, TaskType.EMBEDDING, State.FAILURE)
        ListenerManagement.get_aggregation_document_status(document_id)()


default_split_handle = TextSplitHandle()
split_handles = [
    HTMLSplitHandle(),
    DocSplitHandle(),
    PdfSplitHandle(),
    XlsxSplitHandle(),
    XlsSplitHandle(),
    CsvSplitHandle(),
    ZipSplitHandle(),
    default_split_handle,
]

md_qa_split_handle = MarkdownParseQAHandle()
parse_qa_handle_list = [XlsParseQAHandle(), CsvParseQAHandle(), XlsxParseQAHandle(), ZipParseQAHandle()]
parse_table_handle_list = [CsvParseTableHandle(), XlsParseTableHandle(), XlsxParseTableHandle()]


def convert_uuid_to_str(obj):
    if isinstance(obj, dict):
        return {k: convert_uuid_to_str(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_uuid_to_str(i) for i in obj]
    elif isinstance(obj, uuid.UUID):
        return str(obj)
    else:
        return obj


def build_document_meta(instance):
    # Batch.link_file sets the actual file ID only after validating the upload.
    meta = convert_uuid_to_str(instance.get("meta") or {})
    meta.pop("source_file_id", None)
    meta["allow_download"] = True
    return meta


class BatchCancelInstanceSerializer(serializers.Serializer):
    id_list = serializers.ListField(required=True, child=serializers.UUIDField(required=True), label=_("id list"))
    type = serializers.IntegerField(required=True, label=_("task type"))
    resource_type = serializers.ChoiceField(
        required=False, default=DocumentResourceType.DOCUMENT, choices=DocumentResourceType.choices
    )

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        _type = self.data.get("type")
        try:
            TaskType(_type)
        except Exception:
            raise AppApiException(500, _("task type not support"))


class DocumentNameField(serializers.CharField):
    """Validate the length of the actual name being stored, including spaces."""

    def __init__(self, *, max_length=Document.NAME_MAX_LENGTH, trim_whitespace=False, **kwargs):
        super().__init__(
            label=_("document name"), max_length=max_length, min_length=1, trim_whitespace=trim_whitespace, **kwargs
        )

    def to_internal_value(self, data):
        name = super().to_internal_value(data)
        if name.isspace():
            self.fail("blank")
        return name


class DocumentInstanceSerializer(serializers.Serializer):
    name = DocumentNameField(required=True, source=_("document name"))
    paragraphs = ParagraphInstanceSerializer(required=False, many=True, allow_null=True)
    source_file_id = serializers.UUIDField(required=False, allow_null=True, label=_("source file id"))
    doc_strategy = DocumentStrategySerializer(required=False, allow_null=True)
    meta = serializers.DictField(required=False)
    type = serializers.IntegerField(required=False)


class CancelInstanceSerializer(serializers.Serializer):
    type = serializers.IntegerField(required=True, label=_("task type"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        _type = self.data.get("type")
        try:
            TaskType(_type)
        except Exception:
            raise AppApiException(500, _("task type not support"))


class DocumentEditInstanceSerializer(serializers.Serializer):
    meta = serializers.DictField(required=False)
    name = DocumentNameField(required=False, source=_("document name"))
    hit_handling_method = serializers.CharField(
        required=False,
        validators=[
            validators.RegexValidator(
                regex=re.compile("^optimization|directly_return$"),
                message=_("The type only supports optimization|directly_return"),
                code=500,
            )
        ],
        label=_("hit handling method"),
    )

    directly_return_similarity = serializers.FloatField(
        required=False, max_value=2, min_value=0, label=_("directly return similarity")
    )

    is_active = serializers.BooleanField(required=False, label=_("document is active"))

    @staticmethod
    def get_meta_valid_map():
        knowledge_meta_valid_map = {
            KnowledgeType.BASE: MetaSerializer.BaseMeta,
            KnowledgeType.WEB: MetaSerializer.WebMeta,
        }
        return knowledge_meta_valid_map

    def is_valid(self, *, document: Document = None):
        super().is_valid(raise_exception=True)
        if "meta" in self.data and self.data.get("meta") is not None and self.data.get("meta") != {}:
            knowledge_meta_valid_map = self.get_meta_valid_map()
            valid_class = knowledge_meta_valid_map.get(document.type)
            if valid_class is not None:
                valid_class(data=self.data.get("meta")).is_valid(raise_exception=True)


class DocumentSplitOptions(serializers.Serializer):
    limit = serializers.IntegerField(required=False, label=_("limit"))
    patterns = serializers.ListField(
        required=False, child=serializers.CharField(required=True, label=_("patterns")), label=_("patterns")
    )
    with_filter = serializers.BooleanField(required=False, label=_("Auto Clean"))
    doc_strategy = DocumentStrategySerializer(required=False, allow_null=True)


class DocumentSplitRequest(DocumentSplitOptions):
    file = serializers.ListField(required=True, label=_("file list"))


class DocumentWebInstanceSerializer(serializers.Serializer):
    source_url_list = serializers.ListField(
        required=True,
        label=_("document url list"),
        allow_empty=False,
        child=WebSourceURLField(required=True, max_length=2048, label=_("document url list")),
    )
    selector = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("selector"))
    doc_strategy = DocumentStrategySerializer(required=False, allow_null=True)

    def validate_source_url_list(self, source_url_list):
        # Keep request order while preventing the same page from being imported more than once in one task.
        return list(dict.fromkeys(source_url.strip() for source_url in source_url_list))

    def validate(self, attrs):
        attrs["selector"] = (attrs.get("selector") or "body").strip() or "body"
        attrs["doc_strategy"] = normalize_document_strategy(attrs.get("doc_strategy"))
        return attrs


class DocumentInstanceQASerializer(serializers.Serializer):
    file_list = serializers.ListSerializer(
        required=True, label=_("file list"), child=serializers.FileField(required=True, label=_("file"))
    )


class DocumentInstanceTableSerializer(serializers.Serializer):
    file_list = serializers.ListSerializer(
        required=True, label=_("file list"), child=serializers.FileField(required=True, label=_("file"))
    )


class DocumentInstanceFileIdsSerializer(serializers.Serializer):
    file_id_list = serializers.ListField(
        required=True,
        allow_empty=False,
        child=serializers.UUIDField(),
        label=_("file id list"),
    )

    def validate_file_id_list(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError(_("Duplicate file ids are not allowed"))
        return value


class DocumentSplitByFileRequest(DocumentInstanceFileIdsSerializer, DocumentSplitOptions):
    """Split uploaded sources using the same options as multipart previews."""


class DocumentImportRequest(DocumentInstanceFileIdsSerializer):
    doc_strategy = DocumentStrategySerializer(required=False, allow_null=True)


class DocumentRefreshSerializer(serializers.Serializer):
    state_list = serializers.ListField(required=True, label=_("state list"))


class DocumentBatchRefreshSerializer(serializers.Serializer):
    id_list = serializers.ListField(required=True, label=_("id list"))
    state_list = serializers.ListField(required=True, label=_("state list"))
    resource_type = serializers.ChoiceField(
        required=False, default=DocumentResourceType.DOCUMENT, choices=DocumentResourceType.choices
    )


class DocumentBatchGenerateRelatedSerializer(RelatedQuestionsConfigSerializer):
    document_id_list = serializers.ListField(required=True, child=serializers.UUIDField(), label=_("document id list"))
    state_list = serializers.ListField(required=True, child=serializers.CharField(), label=_("state list"))
    resource_type = serializers.ChoiceField(
        required=False, default=DocumentResourceType.DOCUMENT, choices=DocumentResourceType.choices
    )


class DocumentBatchAddTagSerializer(serializers.Serializer):
    document_ids = serializers.ListField(
        required=True, child=serializers.UUIDField(required=True), label=_("document id list")
    )
    tag_ids = serializers.ListField(required=True, child=serializers.UUIDField(required=True), label=_("tag id list"))
    resource_type = serializers.ChoiceField(
        required=False, default=DocumentResourceType.DOCUMENT, choices=DocumentResourceType.choices
    )


class DocumentMigrateSerializer(serializers.Serializer):
    document_id_list = serializers.ListField(required=True, label=_("document id list"))


class BatchEditHitHandlingSerializer(serializers.Serializer):
    id_list = serializers.ListField(required=True, child=serializers.UUIDField(required=True), label=_("id list"))
    hit_handling_method = serializers.CharField(required=True, label=_("hit handling method"))
    directly_return_similarity = serializers.FloatField(
        required=False, max_value=2, min_value=0, label=_("directly return similarity")
    )
    resource_type = serializers.ChoiceField(
        required=False, default=DocumentResourceType.DOCUMENT, choices=DocumentResourceType.choices
    )

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        if self.data.get("hit_handling_method") not in ["optimization", "directly_return"]:
            raise AppApiException(500, _("The type only supports optimization|directly_return"))


def normalize_document_resource_type(knowledge_id, instance, field_name="id_list"):
    """Legacy batch callers omit resource_type; resolve it from their persisted documents."""
    if instance.get("resource_type") or not instance.get(field_name):
        return instance
    document_ids = serializers.ListField(child=serializers.UUIDField()).run_validation(instance[field_name])
    resource_types = set(
        Document.objects.filter(knowledge_id=knowledge_id, id__in=document_ids).values_list("resource_type", flat=True)
    )
    if len(resource_types) > 1:
        raise serializers.ValidationError(_("Select documents of the same resource type"))
    return {**instance, "resource_type": next(iter(resource_types), DocumentResourceType.DOCUMENT)}


def _lock_document_tags(knowledge_id, tag_ids):
    tags = Tag.objects.select_for_update().filter(knowledge_id=knowledge_id, id__in=tag_ids).order_by("id")
    if {str(tag_id) for tag_id in tags.values_list("id", flat=True)} != set(map(str, tag_ids)):
        raise AppApiException(500, _("Tag id does not exist"))


class DocumentSerializers(serializers.Serializer):
    class Export(serializers.Serializer):
        type = serializers.CharField(
            required=True,
            validators=[
                validators.RegexValidator(
                    regex=re.compile("^csv|excel$"), message=_("The template type only supports excel|csv"), code=500
                )
            ],
            label=_("type"),
        )

        def export(self, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            language = get_language()
            if self.data.get("type") == "csv":
                file = open(
                    os.path.join(PROJECT_DIR, "apps", "knowledge", "template", f"csv_template_{language}.csv"),
                    "rb",
                )
                content = file.read()
                file.close()
                return HttpResponse(
                    content,
                    status=200,
                    headers={
                        "Content-Type": "text/csv",
                        "Content-Disposition": 'attachment; filename="csv_template.csv"',
                    },
                )
            elif self.data.get("type") == "excel":
                file = open(
                    os.path.join(PROJECT_DIR, "apps", "knowledge", "template", f"excel_template_{language}.xlsx"),
                    "rb",
                )
                content = file.read()
                file.close()
                return HttpResponse(
                    content,
                    status=200,
                    headers={
                        "Content-Type": "application/vnd.ms-excel",
                        "Content-Disposition": 'attachment; filename="excel_template.xlsx"',
                    },
                )
            else:
                return None

        def table_export(self, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            language = get_language()
            if self.data.get("type") == "csv":
                file = open(
                    os.path.join(PROJECT_DIR, "apps", "knowledge", "template", f"table_template_{language}.csv"),
                    "rb",
                )
                content = file.read()
                file.close()
                return HttpResponse(
                    content,
                    status=200,
                    headers={
                        "Content-Type": "text/csv",
                        "Content-Disposition": 'attachment; filename="csv_template.csv"',
                    },
                )
            elif self.data.get("type") == "excel":
                file = open(
                    os.path.join(PROJECT_DIR, "apps", "knowledge", "template", f"table_template_{language}.xlsx"),
                    "rb",
                )
                content = file.read()
                file.close()
                return HttpResponse(
                    content,
                    status=200,
                    headers={
                        "Content-Type": "application/vnd.ms-excel",
                        "Content-Disposition": 'attachment; filename="excel_template.xlsx"',
                    },
                )
            else:
                return None

    class Migrate(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        target_knowledge_id = serializers.UUIDField(required=True, label=_("target knowledge id"))
        document_id_list = serializers.ListField(
            required=True, label=_("document list"), child=serializers.UUIDField(required=True, label=_("document id"))
        )

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))
            query_set = QuerySet(Knowledge).filter(id=self.data.get("target_knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))

        @transaction.atomic
        def migrate(self, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            knowledge_id = self.data.get("knowledge_id")
            target_knowledge_id = self.data.get("target_knowledge_id")
            knowledge = QuerySet(Knowledge).filter(id=knowledge_id).first()
            target_knowledge = QuerySet(Knowledge).filter(id=target_knowledge_id).first()
            document_id_list = self.data.get("document_id_list")
            document_list = QuerySet(Document).filter(knowledge_id=knowledge_id, id__in=document_id_list)
            selected_ids = document_list.select_for_update().order_by("id").values_list("id", flat=True)
            if {str(doc_id) for doc_id in selected_ids} != set(document_id_list):
                raise AppApiException(500, _("Document id does not belong to current knowledge"))
            if document_list.filter(
                resource_type=DocumentResourceType.IMAGE
            ).exists() and target_knowledge.type not in (KnowledgeType.BASE, KnowledgeType.WORKFLOW):
                raise AppApiException(
                    500, _("Image documents can only be migrated to a general or workflow knowledge base")
                )
            paragraph_list = QuerySet(Paragraph).filter(knowledge_id=knowledge_id, document_id__in=document_id_list)
            detach_shared_paragraph_images(list(paragraph_list), target_knowledge_id)

            problem_paragraph_mapping_list = QuerySet(ProblemParagraphMapping).filter(paragraph__in=paragraph_list)
            problem_list = QuerySet(Problem).filter(
                id__in=[
                    problem_paragraph_mapping.problem_id for problem_paragraph_mapping in problem_paragraph_mapping_list
                ]
            )
            target_problem_list = list(
                QuerySet(Problem).filter(
                    content__in=[problem.content for problem in problem_list], knowledge_id=target_knowledge_id
                )
            )
            target_handle_problem_list = [
                self.get_target_knowledge_problem(
                    target_knowledge_id, problem_paragraph_mapping, problem_list, target_problem_list
                )
                for problem_paragraph_mapping in problem_paragraph_mapping_list
            ]

            create_problem_list = [
                problem for problem, is_create in target_handle_problem_list if is_create is not None and is_create
            ]
            # 插入问题
            QuerySet(Problem).bulk_create(create_problem_list)
            # 修改mapping
            QuerySet(ProblemParagraphMapping).bulk_update(
                problem_paragraph_mapping_list, ["problem_id", "knowledge_id"]
            )
            if knowledge_id != target_knowledge_id:
                # 标签属于来源知识库，迁移时只解除所选文档的关联。
                DocumentTag.objects.filter(document_id__in=document_id_list).delete()
            # 修改文档
            if knowledge.type == KnowledgeType.BASE.value and target_knowledge.type == KnowledgeType.WEB.value:
                document_list.update(
                    knowledge_id=target_knowledge_id, type=KnowledgeType.WEB, meta={"source_url": "", "selector": ""}
                )
            elif target_knowledge.type == KnowledgeType.BASE.value and knowledge.type == KnowledgeType.WEB.value:
                document_list.update(knowledge_id=target_knowledge_id, type=KnowledgeType.BASE, meta={})
            else:
                document_list.update(knowledge_id=target_knowledge_id)
            model_id = None
            if knowledge.embedding_model_id != target_knowledge.embedding_model_id:
                model_id = get_embedding_model_id_by_knowledge_id(target_knowledge_id)

            pid_list = [paragraph.id for paragraph in paragraph_list]
            # 修改段落信息
            paragraph_list.update(knowledge_id=target_knowledge_id)
            QuerySet(ParagraphAsset).filter(knowledge_id=knowledge_id, document_id__in=document_id_list).update(
                knowledge_id=target_knowledge_id
            )
            # 修改向量信息
            if model_id:
                delete_embedding_by_paragraph_ids(pid_list)
                ListenerManagement.update_status(
                    QuerySet(Document).filter(id__in=document_id_list), TaskType.EMBEDDING, State.PENDING
                )
                ListenerManagement.update_status(
                    QuerySet(Paragraph).filter(document_id__in=document_id_list), TaskType.EMBEDDING, State.PENDING
                )
                ListenerManagement.get_aggregation_document_status_by_query_set(
                    QuerySet(Document).filter(id__in=document_id_list)
                )()
                embedding_by_document_list.delay(document_id_list, model_id)
            else:
                update_embedding_knowledge_id(pid_list, target_knowledge_id)

        @staticmethod
        def get_target_knowledge_problem(
            target_knowledge_id: str, problem_paragraph_mapping, source_problem_list, target_problem_list
        ):
            source_problem_list = [
                source_problem
                for source_problem in source_problem_list
                if source_problem.id == problem_paragraph_mapping.problem_id
            ]
            problem_paragraph_mapping.knowledge_id = target_knowledge_id
            if len(source_problem_list) > 0:
                problem_content = source_problem_list[-1].content
                problem_list = [problem for problem in target_problem_list if problem.content == problem_content]
                if len(problem_list) > 0:
                    problem = problem_list[-1]
                    problem_paragraph_mapping.problem_id = problem.id
                    return problem, False
                else:
                    problem = Problem(id=uuid.uuid7(), knowledge_id=target_knowledge_id, content=problem_content)
                    target_problem_list.append(problem)
                    problem_paragraph_mapping.problem_id = problem.id
                    return problem, True
            return None

    class Query(serializers.Serializer):
        # 知识库id
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        name = DocumentNameField(required=False, allow_null=True, allow_blank=True, trim_whitespace=True)
        hit_handling_method = serializers.CharField(
            required=False, label=_("hit handling method"), allow_null=True, allow_blank=True
        )
        is_active = serializers.BooleanField(required=False, label=_("document is active"), allow_null=True)
        task_type = serializers.IntegerField(required=False, label=_("task type"))
        status = serializers.CharField(required=False, label=_("status"), allow_null=True, allow_blank=True)
        order_by = serializers.CharField(required=False, label=_("order by"), allow_null=True, allow_blank=True)
        tag = serializers.CharField(required=False, label=_("tag"), allow_null=True, allow_blank=True)
        tag_ids = serializers.ListField(
            child=serializers.UUIDField(), allow_null=True, required=False, allow_empty=True
        )
        no_tag = serializers.BooleanField(required=False, default=False, allow_null=True)
        tag_exclude = serializers.BooleanField(required=False, default=False, allow_null=True)
        create_user = serializers.UUIDField(required=False, allow_null=True)
        resource_type = serializers.ChoiceField(
            choices=DocumentResourceType.choices,
            required=False,
            allow_null=True,
            allow_blank=True,
            default=DocumentResourceType.DOCUMENT,
        )

        def get_query_set(self):
            query_set = QuerySet(model=Document)
            query_set = query_set.filter(**{"knowledge_id": self.data.get("knowledge_id")})

            tag_ids = self.data.get("tag_ids")
            no_tag = self.data.get("no_tag")
            tag_exclude = self.data.get("tag_exclude")
            if "name" in self.data and self.data.get("name") is not None:
                query_set = query_set.filter(**{"name__icontains": self.data.get("name")})
            if "hit_handling_method" in self.data and self.data.get("hit_handling_method") not in [None, ""]:
                query_set = query_set.filter(**{"hit_handling_method": self.data.get("hit_handling_method")})
            if "is_active" in self.data and self.data.get("is_active") is not None:
                query_set = query_set.filter(**{"is_active": self.data.get("is_active")})
            tag_links = DocumentTag.objects.filter(tag__knowledge_id=self.data["knowledge_id"])
            if no_tag and tag_ids:
                matched_doc_ids = tag_links.filter(tag_id__in=tag_ids).values_list("document_id", flat=True)
                tagged_doc_ids = tag_links.values_list("document_id", flat=True)
                query_set = query_set.filter(Q(id__in=matched_doc_ids) | ~Q(id__in=tagged_doc_ids))
            elif no_tag:
                tagged_doc_ids = tag_links.values_list("document_id", flat=True)
                query_set = query_set.exclude(id__in=tagged_doc_ids)
            elif tag_ids:
                matched_doc_ids = tag_links.filter(tag_id__in=tag_ids).values_list("document_id", flat=True)
                if tag_exclude:
                    query_set = query_set.exclude(id__in=matched_doc_ids)
                else:
                    query_set = query_set.filter(id__in=matched_doc_ids)

            if "status" in self.data and self.data.get("status") is not None:
                task_type = self.data.get("task_type")
                status = self.data.get("status")
                if task_type is not None:
                    query_set = (
                        query_set.annotate(
                            reversed_status=Reverse("status"),
                            task_type_status=Substr("reversed_status", TaskType(task_type).value, 1),
                        )
                        .filter(task_type_status=State(status).value)
                        .values("id")
                    )
                else:
                    if status != State.SUCCESS.value:
                        query_set = query_set.filter(status__icontains=status)
                    else:
                        query_set = query_set.filter(status__iregex="^[2n]*$")
            if "tag" in self.data and self.data.get("tag") not in [None, ""]:
                tag_name = self.data.get("tag")
                document_id_list = tag_links.filter(
                    Q(tag__key__icontains=tag_name) | Q(tag__value__icontains=tag_name)
                ).values_list("document_id", flat=True)
                query_set = query_set.filter(id__in=document_id_list)
            if "create_user" in self.data and self.data.get("create_user") is not None:
                query_set = query_set.filter(**{"user_id": self.data.get("create_user")})
            query_set = query_set.filter(resource_type=self.data.get("resource_type") or DocumentResourceType.DOCUMENT)
            order_by = self.data.get("order_by", "")
            order_by_query_set = QuerySet(
                model=get_dynamics_model(
                    {
                        "char_length": models.CharField(),
                        "paragraph_count": models.IntegerField(),
                        "hit_num": models.IntegerField(),
                        "last_hit_time": models.DateTimeField(),
                        "nick_name": models.CharField(),
                        "update_time": models.IntegerField(),
                        "create_time": models.DateTimeField(),
                    }
                )
            )
            if order_by:
                order_by_query_set = order_by_query_set.order_by(order_by)
            else:
                order_by_query_set = order_by_query_set.order_by("-create_time", "id")
            return {"document_custom_sql": query_set, "order_by_query": order_by_query_set}

        def list(self):
            self.is_valid(raise_exception=True)
            query_set = self.get_query_set()
            return native_search(
                query_set,
                select_string=get_file_content(
                    os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "list_document.sql")
                ),
            )

        def page(self, current_page, page_size):
            self.is_valid(raise_exception=True)
            query_set = self.get_query_set()
            return native_page_search(
                current_page,
                page_size,
                query_set,
                select_string=get_file_content(
                    os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "list_document.sql")
                ),
            )

    class Sync(serializers.Serializer):
        workspace_id = serializers.CharField(required=False, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=False, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        strategy_mode = serializers.ChoiceField(
            choices=["default", "custom"], required=False, default="default", label=_("document strategy mode")
        )
        doc_strategy = DocumentStrategySerializer(required=False, allow_null=True)

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            DocumentSyncStrategySerializer(
                data={
                    "strategy_mode": self.validated_data.get("strategy_mode", "default"),
                    "doc_strategy": self.validated_data.get("doc_strategy"),
                }
            ).is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))
            document_id = self.data.get("document_id")
            first = QuerySet(Document).filter(id=document_id, knowledge_id=self.data.get("knowledge_id")).first()
            if first is None:
                raise AppApiException(500, _("document id not exist"))
            if not is_workflow_web_document(first) and (
                first.type != KnowledgeType.WEB or first.resource_type != DocumentResourceType.DOCUMENT
            ):
                raise AppApiException(500, _("Synchronization is only supported for web site types"))

        @transaction.atomic
        def sync(self, with_valid=True, with_embedding=True, response: Fork.Response | None = None, user=None):
            if with_valid:
                self.is_valid(raise_exception=True)
            document_id = self.initial_data.get("document_id")
            document = (
                QuerySet(Document).filter(id=document_id, knowledge_id=self.initial_data.get("knowledge_id")).first()
            )
            if document is None:
                raise AppApiException(500, _("document id not exist"))
            if is_workflow_web_document(document):
                return sync_workflow_web_document(document, user)
            state = State.SUCCESS
            if document.type != KnowledgeType.WEB or document.resource_type != DocumentResourceType.DOCUMENT:
                return True
            try:
                with transaction.atomic():
                    ListenerManagement.update_status(
                        QuerySet(Document).filter(id=document_id), TaskType.SYNC, State.PENDING
                    )
                    ListenerManagement.get_aggregation_document_status(document_id)()
                    source_url = document.meta.get("source_url")
                    selector_list = (
                        document.meta.get("selector").split(" ")
                        if "selector" in document.meta and document.meta.get("selector") is not None
                        else []
                    )
                    result = response or Fork(source_url, selector_list).fork()
                    if result.status == 200:
                        strategy_mode = self.validated_data.get("strategy_mode", "default") if with_valid else "default"
                        split_strategy = normalize_document_strategy(
                            self.validated_data.get("doc_strategy")
                            if strategy_mode == "custom"
                            else document.doc_strategy
                        )
                        content = internalize_web_images(result.content, document.knowledge_id)
                        paragraphs = parse_web_content(content, split_strategy)
                        incoming_source_hash = document_source_hash(prepare_remote_paragraphs(paragraphs))
                        incoming_strategy_hashes = strategy_hashes(split_strategy)
                        strategy_unchanged = all(
                            getattr(document, key) == value for key, value in incoming_strategy_hashes.items()
                        )
                        if document.source_hash == incoming_source_hash and strategy_unchanged:
                            document.last_sync_time = timezone.now()
                            document.save(update_fields=["last_sync_time"])
                            merge_result = None
                            changed_paragraphs = QuerySet(Paragraph).none()
                            bind_paragraph_image_files(QuerySet(ParagraphAsset).filter(document_id=document_id))
                            # Older Web syncs retained missing source paragraphs after advancing the source hash.
                            removed_ids = (
                                QuerySet(Paragraph)
                                .filter(
                                    document_id=document_id,
                                    origin=ContentOrigin.SYNCED,
                                    sync_state=SyncState.REMOTE_DELETED,
                                )
                                .exclude(local_state=LocalState.MODIFIED)
                                .values_list("id", flat=True)
                            )
                        else:
                            merge_result = IncrementalDocumentSync(document, split_strategy).merge(paragraphs)
                            changed_paragraphs = QuerySet(Paragraph).filter(id__in=merge_result.reembed_ids)
                            removed_ids = merge_result.disabled_ids
                        assets = sync_paragraph_assets(changed_paragraphs, document.visual_strategy_hash)
                        defer_visual_assets(assets, split_strategy, schedule=not with_embedding)
                        # Reconcile images first so assets reused by surviving paragraphs keep their identity.
                        if removed_ids and delete_synced_paragraph_data(document_id, removed_ids):
                            update_document_char_length(document_id)
                        # 只重建新增或有效内容变化的向量，稳定段落 ID 与问题关联都保持不变。
                        if with_embedding and merge_result is not None and merge_result.reembed_ids:
                            embedding_model_id = get_embedding_model_id_by_knowledge_id(document.knowledge_id)
                            ListenerManagement.update_status(changed_paragraphs, TaskType.EMBEDDING, State.PENDING)
                            ListenerManagement.get_aggregation_document_status(document_id)()
                            transaction.on_commit(
                                partial(
                                    _enqueue_sync_embedding,
                                    embedding_by_paragraph_list,
                                    (list(merge_result.reembed_ids), embedding_model_id),
                                    document_id,
                                    list(merge_result.reembed_ids),
                                ),
                                robust=True,
                            )

                    else:
                        state = State.FAILURE
            except Exception as e:
                maxkb_logger.error(f"{str(e)}:{traceback.format_exc()}")
                state = State.FAILURE
            ListenerManagement.update_status(QuerySet(Document).filter(id=document_id), TaskType.SYNC, state)
            ListenerManagement.update_status(QuerySet(Paragraph).filter(document_id=document_id), TaskType.SYNC, state)
            ListenerManagement.get_aggregation_document_status(document_id)()
            return True

    class Operate(serializers.Serializer):
        workspace_id = serializers.CharField(required=False, label=_("workspace id"), allow_blank=True)
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))
            document_id = self.data.get("document_id")
            knowledge_id = self.data.get("knowledge_id")
            if not QuerySet(Document).filter(id=document_id, knowledge_id=knowledge_id).exists():
                raise AppApiException(500, _("document id not exist"))

        @staticmethod
        def _export_data(knowledge_id, document_ids):
            documents = DocumentSerializers.Batch.get_export_documents(knowledge_id, document_ids)
            if len(documents) != len(set(document_ids)):
                raise AppApiException(500, _("document id not exist"))
            paragraphs = native_search(
                QuerySet(Paragraph)
                .filter(knowledge_id=knowledge_id, document_id__in=document_ids)
                .order_by("position"),
                get_file_content(
                    os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "list_paragraph_document_name.sql")
                ),
            )
            mappings = native_search(
                QuerySet(ProblemParagraphMapping).filter(knowledge_id=knowledge_id, document_id__in=document_ids),
                get_file_content(os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "list_problem_mapping.sql")),
                with_table_name=True,
            )
            rows, titles = DocumentSerializers.Operate.merge_problem(paragraphs, mappings, documents)
            return DocumentSerializers.Operate.get_workbook(rows, titles), paragraphs, documents

        def export(self, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            workbook, _, _ = self._export_data(self.data["knowledge_id"], [self.data["document_id"]])
            response = HttpResponse(content_type="application/vnd.ms-excel")
            response["Content-Disposition"] = 'attachment; filename="data.xlsx"'
            workbook.save(response)
            return response

        def export_zip(self, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            knowledge_id = self.data["knowledge_id"]
            workbook, paragraphs, documents = self._export_data(knowledge_id, [self.data["document_id"]])
            response = HttpResponse(content_type="application/zip")
            response["Content-Disposition"] = f'attachment; filename="{documents[0].name.strip()}.zip"'
            self._write_zip(response, workbook, paragraphs, knowledge_id, "document.xlsx")
            return response

        @staticmethod
        def _write_zip(response, workbook, paragraphs, knowledge_id, filename):
            references = (parse_image(p["content"]) + parse_file_link(p["content"]) for p in paragraphs)
            zip_buffer = io.BytesIO()
            with TemporaryDirectory() as tempdir:
                workbook.save(os.path.join(tempdir, filename))
                write_image(tempdir, references, knowledge_id)
                zip_dir(tempdir, zip_buffer)
            response.write(zip_buffer.getvalue())

        def download_source_file(self, mk_file_auth=None, *, with_file_auth=True):
            """Only a caller with its own download authorization may disable file auth."""
            self.is_valid(raise_exception=True)
            document_id = self.data.get("document_id")
            source_file_id = (
                QuerySet(Document).filter(id=document_id).values_list("meta__source_file_id", flat=True).first()
            )
            files = QuerySet(File).filter(source_id=document_id, source_type=FileSourceType.DOCUMENT)
            file = files.filter(id=source_file_id).first() if source_file_id else None
            file = file or files.first()
            if not file:
                raise AppApiException(500, _("File not exist. Only manually uploaded documents are supported"))
            return FileSerializer.Operate(data={"id": file.id}).get(
                mk_file_auth=mk_file_auth, with_valid=True, with_file_auth=with_file_auth
            )

        def one(self, with_valid=False):
            self.is_valid(raise_exception=True)
            query_set = QuerySet(model=Document)
            query_set = query_set.filter(id=self.data["document_id"], knowledge_id=self.data["knowledge_id"])
            return native_search(
                {"document_custom_sql": query_set, "order_by_query": QuerySet(Document).order_by("-create_time", "id")},
                select_string=get_file_content(
                    os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "list_document.sql")
                ),
                with_search_one=True,
            )

        def edit(self, instance: Dict, with_valid=False):
            if with_valid:
                self.is_valid(raise_exception=True)
            _document = QuerySet(Document).get(id=self.data["document_id"], knowledge_id=self.data["knowledge_id"])
            if with_valid:
                DocumentEditInstanceSerializer(data=instance).is_valid(document=_document)
            if isinstance(instance.get("meta"), dict):
                # Only the source-file upload and sync paths can change file ownership.
                meta = dict(instance["meta"])
                meta.pop("source_file_id", None)
                if "source_file_id" in (_document.meta or {}):
                    meta["source_file_id"] = _document.meta["source_file_id"]
                instance = {**instance, "meta": meta}
            update_keys = ["name", "is_active", "hit_handling_method", "directly_return_similarity", "meta"]
            for update_key in update_keys:
                if update_key in instance and instance.get(update_key) is not None:
                    _document.__setattr__(update_key, instance.get(update_key))
            _document.save()
            if (
                _document.resource_type == DocumentResourceType.IMAGE
                and "name" in instance
                and instance.get("name") is not None
            ):
                QuerySet(File).filter(source_id=str(_document.id), source_type=FileSourceType.DOCUMENT).update(
                    file_name=instance["name"]
                )
            return self.one()

        def cancel(self, instance, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
                CancelInstanceSerializer(data=instance).is_valid()
            document_id = self.data.get("document_id")
            ListenerManagement.update_status(
                QuerySet(Paragraph)
                .annotate(
                    reversed_status=Reverse("status"),
                    task_type_status=Substr("reversed_status", TaskType(instance.get("type")).value, 1),
                )
                .filter(task_type_status__in=[State.PENDING.value, State.STARTED.value])
                .filter(document_id=document_id)
                .values("id"),
                TaskType(instance.get("type")),
                State.REVOKE,
            )
            ListenerManagement.update_status(
                QuerySet(Document)
                .annotate(
                    reversed_status=Reverse("status"),
                    task_type_status=Substr("reversed_status", TaskType(instance.get("type")).value, 1),
                )
                .filter(task_type_status__in=[State.PENDING.value, State.STARTED.value])
                .filter(id=document_id)
                .values("id"),
                TaskType(instance.get("type")),
                State.REVOKE,
            )
            return True

        @transaction.atomic
        def delete(self):
            self.is_valid(raise_exception=True)
            delete_document_data([self.data["document_id"]], knowledge_id=self.data["knowledge_id"])
            return True

        def refresh(self, state_list=None, with_valid=True, raise_on_enqueue_failure=True, ignore_queued=False):
            if state_list is None:
                state_list = [
                    State.PENDING.value,
                    State.STARTED.value,
                    State.SUCCESS.value,
                    State.FAILURE.value,
                    State.REVOKE.value,
                    State.REVOKED.value,
                    State.IGNORED.value,
                ]
            if with_valid:
                self.is_valid(raise_exception=True)
            knowledge = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id")).first()
            embedding_model_id = knowledge.embedding_model_id
            # Resolve the model in the worker so a missing model cannot reject imported content.
            document_id = self.data.get("document_id")

            def prepare_embedding():
                ListenerManagement.update_status(
                    QuerySet(Document).filter(id=document_id), TaskType.EMBEDDING, State.PENDING
                )
                ListenerManagement.update_status(
                    QuerySet(Paragraph)
                    .annotate(
                        reversed_status=Reverse("status"),
                        task_type_status=Substr("reversed_status", TaskType.EMBEDDING.value, 1),
                    )
                    .filter(task_type_status__in=state_list, document_id=document_id)
                    .values("id"),
                    TaskType.EMBEDDING,
                    State.PENDING,
                )
                ListenerManagement.get_aggregation_document_status(document_id)()

            def enqueue_embedding():
                try:
                    with transaction.atomic():
                        if not QuerySet(Document).select_for_update().filter(id=document_id).exists():
                            return
                        prepare_embedding()
                        embedding_by_document.delay(document_id, embedding_model_id, state_list)
                except AlreadyQueued:
                    if ignore_queued:
                        return
                    raise AppApiException(500, _("The task is being executed, please do not send it repeatedly."))

            if raise_on_enqueue_failure:
                transaction.on_commit(enqueue_embedding)
            else:
                prepare_embedding()
                transaction.on_commit(
                    partial(
                        _enqueue_sync_embedding,
                        embedding_by_document,
                        (document_id, embedding_model_id, state_list),
                        document_id,
                    ),
                    robust=True,
                )

        def tokenize(self, state_list=None, with_valid=True):
            if state_list is None:
                state_list = [
                    State.PENDING.value,
                    State.STARTED.value,
                    State.SUCCESS.value,
                    State.FAILURE.value,
                    State.REVOKE.value,
                    State.REVOKED.value,
                    State.IGNORED.value,
                ]
            if with_valid:
                self.is_valid(raise_exception=True)
            document_id = self.data.get("document_id")
            ListenerManagement.update_status(
                QuerySet(Document).filter(id=document_id), TaskType.TOKENIZE, State.PENDING
            )
            ListenerManagement.update_status(
                QuerySet(Paragraph)
                .annotate(
                    reversed_status=Reverse("status"),
                    task_type_status=Coalesce(
                        NullIf(Substr("reversed_status", TaskType.TOKENIZE.value, 1), Value("")),
                        Value("n"),
                    ),
                )
                .filter(task_type_status__in=state_list, document_id=document_id)
                .values("id"),
                TaskType.TOKENIZE,
                State.PENDING,
            )
            ListenerManagement.get_aggregation_document_status(document_id)()

            try:
                tokenize_by_document.delay(document_id, state_list)
            except AlreadyQueued:
                raise AppApiException(500, _("The task is being executed, please do not send it repeatedly."))

        @staticmethod
        def get_workbook(data_dict, document_dict):
            # 创建工作簿对象
            workbook = openpyxl.Workbook()
            workbook.remove(workbook.active)
            if len(data_dict.keys()) == 0:
                data_dict["sheet"] = []
            for sheet_id in data_dict:
                # 添加工作表
                worksheet = workbook.create_sheet(document_dict.get(sheet_id))
                data = [
                    [
                        gettext("Section title (optional)"),
                        gettext("Section content (required, question answer, no more than 4096 characters)"),
                        gettext("Question (optional, one per line in the cell)"),
                    ],
                    *data_dict.get(sheet_id, []),
                ]
                # 写入数据到工作表
                for row_idx, row in enumerate(data):
                    for col_idx, col in enumerate(row):
                        cell = worksheet.cell(row=row_idx + 1, column=col_idx + 1)
                        if isinstance(col, str):
                            col = re.sub(ILLEGAL_CHARACTERS_RE, "", col)
                            if col.startswith(("=", "+", "-", "@")):
                                col = "\ufeff" + col
                        cell.value = col
                    # 创建HttpResponse对象返回Excel文件
            return workbook

        @staticmethod
        def merge_problem(paragraph_list: List[Dict], problem_mapping_list: List[Dict], document_list):
            result = {}
            document_names = {}
            used_names = set()
            for document in document_list:
                base = DocumentSerializers.Operate.reset_document_name(document.name)
                name = base
                index = 0
                while name.casefold() in used_names:
                    index += 1
                    suffix = str(index)
                    name = base[: 31 - len(suffix)] + suffix
                used_names.add(name.casefold())
                document_names[document.id] = name
                result[document.id] = []

            questions = defaultdict(list)
            for mapping in problem_mapping_list:
                questions[mapping["paragraph_id"]].append(mapping["content"])
            for paragraph in paragraph_list:
                result[paragraph["document_id"]].append(
                    [paragraph.get("title"), paragraph.get("content"), "\n".join(questions[paragraph["id"]])]
                )
            # 完整知识库导出使用空行保存没有分段的文档元数据。
            for rows in result.values():
                if not rows:
                    rows.append([])
            return result, document_names

        @staticmethod
        def reset_document_name(document_name):
            basename = (document_name or "").replace("\\", "/").rsplit("/", 1)[-1]
            name = re.sub(r"[\[\]:*?]", "_", ILLEGAL_CHARACTERS_RE.sub("", basename))
            return name.strip().strip("'")[:31].rstrip("'") or "Sheet"

    class Create(serializers.Serializer):
        workspace_id = serializers.CharField(required=False, label=_("workspace id"), allow_null=True)
        knowledge_id = serializers.UUIDField(required=True, label=_("document id"))
        user_id = serializers.UUIDField(required=False, label=_("user id"), allow_null=True)

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            if not QuerySet(Knowledge).filter(id=self.data.get("knowledge_id")).exists():
                raise AppApiException(10000, _("knowledge id not exist"))
            return True

        @staticmethod
        def post_embedding(result, document_id, knowledge_id, raise_on_enqueue_failure=True):
            operation = DocumentSerializers.Operate(data={"knowledge_id": knowledge_id, "document_id": document_id})
            if raise_on_enqueue_failure:
                operation.refresh()
            else:
                operation.refresh(raise_on_enqueue_failure=False)
            return result

        @post(post_function=post_embedding)
        @transaction.atomic
        def save(self, instance: Dict, with_valid=True, raise_on_enqueue_failure=True, **kwargs):
            request = DocumentInstanceSerializer(data=instance)
            if with_valid or instance.get("source_file_id"):
                request.is_valid(raise_exception=True)
            if with_valid:
                self.is_valid(raise_exception=True)
            knowledge_id = self.data.get("knowledge_id")
            user_id = self.data.get("user_id")
            document_paragraph_model = self.get_document_paragraph_model(knowledge_id, user_id, instance)

            document_model = document_paragraph_model.get("document")
            if instance.get("source_file_id"):
                DocumentSerializers.Batch.link_file([document_model], [request.validated_data], knowledge_id, user_id)
            paragraph_model_list = document_paragraph_model.get("paragraph_model_list")
            problem_paragraph_object_list = document_paragraph_model.get("problem_paragraph_object_list")
            problem_model_list, problem_paragraph_mapping_list = ProblemParagraphManage(
                problem_paragraph_object_list, knowledge_id
            ).to_problem_model_list()
            # 插入文档
            document_model.save()
            # 批量插入段落
            if len(paragraph_model_list) > 0:
                max_position = (
                    Paragraph.objects.filter(document_id=document_model.id).aggregate(max_position=Max("position"))[
                        "max_position"
                    ]
                    or 0
                )
                for i, paragraph in enumerate(paragraph_model_list):
                    paragraph.position = max_position + i + 1
                QuerySet(Paragraph).bulk_create(paragraph_model_list)
            # 批量插入问题
            QuerySet(Problem).bulk_create(problem_model_list) if len(problem_model_list) > 0 else None
            # 批量插入关联问题
            QuerySet(ProblemParagraphMapping).bulk_create(problem_paragraph_mapping_list) if len(
                problem_paragraph_mapping_list
            ) > 0 else None
            IncrementalDocumentSync(document_model, document_model.doc_strategy)._sync_title_questions(
                list(QuerySet(Paragraph).filter(document_id=document_model.id))
            )
            assets = sync_paragraph_assets(
                QuerySet(Paragraph).filter(document_id=document_model.id), document_model.visual_strategy_hash
            )
            defer_visual_assets(assets, document_model.doc_strategy)
            document_id = str(document_model.id)
            return (
                DocumentSerializers.Operate(data={"knowledge_id": knowledge_id, "document_id": document_id}).one(
                    with_valid=True
                ),
                document_id,
                knowledge_id,
                raise_on_enqueue_failure,
            )

        @staticmethod
        def get_paragraph_model(document_model, paragraph_list: List):
            knowledge_id = document_model.knowledge_id
            paragraph_model_list = []
            problem_paragraph_object_list = []
            for instance in paragraph_list:
                models = ParagraphSerializers.Create.get_paragraph_problem_model(
                    knowledge_id, document_model.id, instance
                )
                paragraph_model_list.append(models["paragraph"])
                problem_paragraph_object_list.extend(models["problem_paragraph_object_list"])

            return {
                "document": document_model,
                "paragraph_model_list": paragraph_model_list,
                "problem_paragraph_object_list": problem_paragraph_object_list,
            }

        @staticmethod
        def get_document_paragraph_model(knowledge_id, user_id, instance: Dict):
            strategy = normalize_document_strategy(instance.get("doc_strategy"))
            hashes = strategy_hashes(strategy)
            paragraphs = instance.get("paragraphs", [])
            origin = (
                ContentOrigin.SYNCED
                if instance.get("source_file_id") or instance.get("type") in [KnowledgeType.WEB, KnowledgeType.LARK]
                else ContentOrigin.MANUAL
            )
            normalized_paragraphs = [
                {
                    **paragraph,
                    "origin": paragraph.get("origin", origin),
                    "child_length": strategy["split"]["child_length"],
                }
                for paragraph in paragraphs
            ]
            if origin == ContentOrigin.SYNCED:
                normalized_paragraphs = prepare_remote_paragraphs(normalized_paragraphs)
            document_model = Document(
                **{
                    "knowledge_id": knowledge_id,
                    "id": uuid.uuid7(),
                    "name": instance.get("name"),
                    "char_length": reduce(
                        lambda x, y: x + y, [len(p.get("content")) for p in normalized_paragraphs], 0
                    ),
                    "meta": build_document_meta(instance),
                    "doc_strategy": strategy,
                    "source_hash": document_source_hash(normalized_paragraphs),
                    **hashes,
                    "type": instance.get("type") if instance.get("type") is not None else KnowledgeType.BASE,
                    # Standalone images must go through ImageDocumentService so that file validation,
                    # visual processing and ParagraphAsset creation cannot be bypassed.
                    "resource_type": DocumentResourceType.DOCUMENT,
                    "user_id": user_id,
                }
            )

            return DocumentSerializers.Create.get_paragraph_model(document_model, normalized_paragraphs)

        def save_web(self, instance: Dict, with_valid=True):
            request_serializer = DocumentWebInstanceSerializer(data=instance)
            if with_valid:
                request_serializer.is_valid(raise_exception=True)
                self.is_valid(raise_exception=True)
                instance = request_serializer.validated_data
            else:
                instance = {
                    **instance,
                    "selector": (instance.get("selector") or "body").strip() or "body",
                    "doc_strategy": normalize_document_strategy(instance.get("doc_strategy")),
                }
            knowledge_id = self.data.get("knowledge_id")
            user_id = self.data.get("user_id")
            source_url_list = instance.get("source_url_list")
            selector = instance.get("selector")
            celery_app.send_task(
                "celery:sync_web_document",
                args=[knowledge_id, user_id, source_url_list, selector, instance.get("doc_strategy")],
            )

        def save_qa(self, instance: Dict, with_valid=True):
            if with_valid:
                DocumentInstanceQASerializer(data=instance).is_valid(raise_exception=True)
                self.is_valid(raise_exception=True)
            file_list = instance.get("file_list")
            knowledge = Knowledge.objects.get(id=self.data.get("knowledge_id"))
            validate_knowledge_file_size(knowledge, file_list)
            document_list = flat_map([self.parse_qa_file(file) for file in file_list])
            return DocumentSerializers.Batch(
                data={
                    "knowledge_id": self.data.get("knowledge_id"),
                    "workspace_id": self.data.get("workspace_id"),
                    "user_id": self.data.get("user_id"),
                }
            ).batch_save(document_list)

        def save_table(self, instance: Dict, with_valid=True):
            if with_valid:
                DocumentInstanceTableSerializer(data=instance).is_valid(raise_exception=True)
                self.is_valid(raise_exception=True)
            file_list = instance.get("file_list")
            knowledge = Knowledge.objects.get(id=self.data.get("knowledge_id"))
            validate_knowledge_file_size(knowledge, file_list)
            document_list = flat_map([self.parse_table_file(file) for file in file_list])
            return DocumentSerializers.Batch(
                data={
                    "knowledge_id": self.data.get("knowledge_id"),
                    "workspace_id": self.data.get("workspace_id"),
                    "user_id": self.data.get("user_id"),
                }
            ).batch_save(document_list)

        def save_text(self, instance: Dict):
            request_serializer = DocumentImportRequest(data=instance)
            request_serializer.is_valid(raise_exception=True)
            file_ids = request_serializer.validated_data["file_id_list"]
            knowledge, source_files = self._get_uploaded_files(file_ids)
            strategy = request_serializer.validated_data.get("doc_strategy")
            # For older uploads without a central-directory count, reuse the bytes if parsing locally.
            legacy_content = {}
            for source in source_files:
                if not source.file_name.lower().endswith(".zip"):
                    continue
                count = source.meta.get("zip_markdown_count")
                if not isinstance(count, int):
                    legacy_content[source.id] = source.get_bytes()
                    count = File.count_zip_markdown(legacy_content[source.id])
                if count > IMPORT_BATCH_SIZE:
                    submit_document_import(dict(self.data), file_ids, strategy=strategy)
                    return []
            with transaction.atomic(), ExitStack() as stack:
                files = [
                    stack.enter_context(
                        ContentFile(
                            legacy_content[source.id] if source.id in legacy_content else source.get_bytes(),
                            name=source.file_name,
                        )
                    )
                    for source in source_files
                ]
                validate_knowledge_file_size(knowledge, files)
                documents = DocumentSerializers.Split(data=self.initial_data).parse(
                    {"file": files, "doc_strategy": strategy},
                    source_file_ids=[source_file.id for source_file in source_files],
                )
                if not any(document.get("content") for document in documents):
                    raise AppApiException(500, _("No importable paragraphs found"))
                document_list = [
                    {
                        **{key: value for key, value in document.items() if key != "content"},
                        "paragraphs": document["content"],
                    }
                    for document in documents
                ]
                return DocumentSerializers.Batch(data=self.initial_data).batch_save(
                    document_list, allow_background=False
                )

        def save_table_by_file_ids(self, instance: Dict):
            return self._save_by_file_ids(instance, self.parse_table_file)

        def save_qa_by_file_ids(self, instance: Dict):
            return self._save_by_file_ids(instance, self.parse_qa_file)

        def _save_by_file_ids(self, instance: Dict, parse_file):
            request_serializer = DocumentInstanceFileIdsSerializer(data=instance)
            request_serializer.is_valid(raise_exception=True)
            file_ids = request_serializer.validated_data["file_id_list"]
            knowledge, source_files = self._get_uploaded_files(file_ids)
            document_list = []
            for source_file in source_files:
                with ContentFile(source_file.get_bytes(), name=source_file.file_name) as file:
                    validate_knowledge_file_size(knowledge, [file])
                    document_list.extend(parse_file(file, source_file_id=source_file.id))
            return DocumentSerializers.Batch(data=self.data).batch_save(document_list)

        def _get_uploaded_files(self, file_ids):
            self.is_valid(raise_exception=True)
            knowledge_id = self.data.get("knowledge_id")
            knowledge = QuerySet(Knowledge).filter(id=knowledge_id, workspace_id=self.data.get("workspace_id")).first()
            if knowledge is None:
                raise AppApiException(500, _("Knowledge id does not exist"))
            temporary_types = [
                FileSourceType.TEMPORARY_30_MINUTE,
                FileSourceType.TEMPORARY_120_MINUTE,
                FileSourceType.TEMPORARY_1_DAY,
            ]
            files = {
                file.id: file
                for file in QuerySet(File).filter(
                    Q(source_type=FileSourceType.KNOWLEDGE, source_id=str(knowledge_id))
                    | Q(source_type__in=temporary_types, meta__user_id=str(self.data.get("user_id"))),
                    id__in=file_ids,
                )
            }
            if len(files) != len(file_ids):
                raise AppApiException(500, _("File does not exist or no permission to access"))
            source_files = [files[file_id] for file_id in file_ids]
            validate_knowledge_file_size(knowledge, source_files)
            return knowledge, source_files

        def parse_qa_file(self, file, source_file_id=None):
            get_buffer = FileBufferHandle().get_buffer
            for parse_qa_handle in parse_qa_handle_list:
                if parse_qa_handle.support(file, get_buffer):
                    documents = parse_qa_handle.handle(file, get_buffer, self.save_image)
                    break
            else:
                raise AppApiException(500, _("Unsupported file format"))

            # 解析成功后再保存直传的源文件，避免无效压缩包留在知识库中。
            if source_file_id is None:
                source_file_id = uuid.uuid7()
                source_file = File(
                    id=source_file_id,
                    file_name=file.name,
                    source_type=FileSourceType.KNOWLEDGE,
                    source_id=self.data.get("knowledge_id"),
                    meta={},
                )
                source_file.save(get_buffer(file))
            for doc in documents:
                doc["name"] = imported_document_name(doc["name"])
                doc["source_file_id"] = source_file_id
            return documents

        def parse_table_file(self, file, source_file_id=None):
            if source_file_id is None:
                source_file_id = uuid.uuid7()
                source_file = File(
                    id=source_file_id,
                    file_name=file.name,
                    source_type=FileSourceType.KNOWLEDGE,
                    source_id=self.data.get("knowledge_id"),
                    meta={},
                )
                source_file.save(file.read())
                file.seek(0)

            get_buffer = FileBufferHandle().get_buffer
            for parse_table_handle in parse_table_handle_list:
                if parse_table_handle.support(file, get_buffer):
                    documents = parse_table_handle.handle(file, get_buffer, self.save_image)
                    for doc in documents:
                        doc["name"] = imported_document_name(doc["name"])
                        doc["source_file_id"] = source_file_id
                    return documents
            raise AppApiException(500, _("Unsupported file format"))

        def save_image(self, image_list):
            if image_list is not None and len(image_list) > 0:
                exist_image_list = [
                    str(i.get("id")) for i in QuerySet(File).filter(id__in=[i.id for i in image_list]).values("id")
                ]
                save_image_list = [image for image in image_list if not exist_image_list.__contains__(str(image.id))]
                save_image_list = list({img.id: img for img in save_image_list}.values())
                # save image
                for file in save_image_list:
                    file_bytes = file.meta.pop("content")
                    file.meta["knowledge_id"] = self.data.get("knowledge_id")
                    file.source_type = FileSourceType.KNOWLEDGE
                    file.source_id = self.data.get("knowledge_id")
                    file.save(file_bytes)

    class Split(serializers.Serializer):
        workspace_id = serializers.CharField(required=False, label=_("workspace id"), allow_null=True)
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        user_id = serializers.UUIDField(required=False, label=_("user id"), allow_null=True)

        def is_valid(self, *, instance=None, raise_exception=True):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            knowledge = query_set.first()
            if knowledge is None:
                raise AppApiException(500, _("Knowledge id does not exist"))
            files = instance.get("file")
            validate_knowledge_file_size(knowledge, files)

        def parse(self, instance, source_file_ids=None):
            self.is_valid(instance=instance, raise_exception=True)
            request_serializer = DocumentSplitRequest(data=instance)
            request_serializer.is_valid(raise_exception=True)
            validated_data = request_serializer.validated_data

            file_list = validated_data.get("file")
            strategy_input = validated_data.get("doc_strategy") or {
                "split": {
                    "patterns": validated_data.get("patterns"),
                    "limit": validated_data.get("limit", 4096),
                    "auto_clean": validated_data.get("with_filter", False),
                }
            }
            strategy = normalize_file_document_strategy(strategy_input)
            documents = reduce(
                lambda x, y: [*x, *y],
                [
                    self.file_to_paragraph(
                        f,
                        strategy["split"].get("patterns"),
                        strategy["split"].get("auto_clean", False),
                        strategy["split"]["limit"],
                        source_file_id=source_file_ids[index] if source_file_ids is not None else None,
                    )
                    for index, f in enumerate(file_list)
                ],
                [],
            )
            for document in documents:
                # File handlers already apply the v2 split rules; keep their paragraphs intact.
                document["name"] = imported_document_name(document["name"])
                document["doc_strategy"] = strategy
            return documents

        def parse_by_file_ids(self, instance):
            request_serializer = DocumentSplitByFileRequest(data=instance)
            request_serializer.is_valid(raise_exception=True)
            file_ids = request_serializer.validated_data["file_id_list"]
            _, source_files = DocumentSerializers.Create(data=self.initial_data)._get_uploaded_files(file_ids)
            with ExitStack() as stack:
                files = [
                    stack.enter_context(ContentFile(source_file.get_bytes(), name=source_file.file_name))
                    for source_file in source_files
                ]
                documents = self.parse(
                    {**request_serializer.validated_data, "file": files},
                    source_file_ids=[source_file.id for source_file in source_files],
                )
            return documents

        def save_image(self, image_list):
            if not image_list:
                return
            images = {str(image.id): image for image in image_list}
            existing = {str(row["id"]) for row in QuerySet(File).filter(id__in=images).values("id")}
            uploads = []
            for image_id, file in images.items():
                if image_id in existing:
                    continue
                file.meta["preview_knowledge_id"] = str(self.data.get("knowledge_id"))
                file.meta["user_id"] = str(self.data.get("user_id"))
                file.source_type = FileSourceType.TEMPORARY_120_MINUTE
                file.source_id = FileSourceType.TEMPORARY_120_MINUTE
                uploads.append((file, file.meta.pop("content")))
            File.save_new_files(uploads)

        def file_to_paragraph(self, file, pattern_list: List, with_filter: bool, limit: int, source_file_id=None):
            file_id = source_file_id
            if file_id is None:
                # 预览上传保存源文件；直接导入复用已上传的文件 ID。
                file_id = uuid.uuid7()
                raw_file = File(
                    id=file_id,
                    file_name=file.name,
                    file_size=file.size,
                    source_type=FileSourceType.TEMPORARY_120_MINUTE,
                    source_id=FileSourceType.TEMPORARY_120_MINUTE,
                    meta={"user_id": str(self.data.get("user_id"))},
                )
                raw_file.save(file.read())
                file.seek(0)

            get_buffer = FileBufferHandle().get_buffer
            for split_handle in split_handles:
                if split_handle.support(file, get_buffer):
                    result = split_handle.handle(file, pattern_list, with_filter, limit, get_buffer, self.save_image)
                    if isinstance(result, list):
                        for item in result:
                            item["source_file_id"] = file_id
                        return result
                    result["source_file_id"] = file_id
                    return [result]
            result = default_split_handle.handle(file, pattern_list, with_filter, limit, get_buffer, self.save_image)
            if isinstance(result, list):
                for item in result:
                    item["source_file_id"] = file_id
                return result
            result["source_file_id"] = file_id
            return [result]

    class SplitPattern(serializers.Serializer):
        workspace_id = serializers.CharField(required=False, label=_("workspace id"), allow_null=True)
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))

        @staticmethod
        def list():
            return [
                {"key": "#", "value": "(?<=^)# .*|(?<=\\n)# .*"},
                {"key": "##", "value": "(?<=\\n)(?<!#)## (?!#).*|(?<=^)(?<!#)## (?!#).*"},
                {"key": "###", "value": "(?<=\\n)(?<!#)### (?!#).*|(?<=^)(?<!#)### (?!#).*"},
                {"key": "####", "value": "(?<=\\n)(?<!#)#### (?!#).*|(?<=^)(?<!#)#### (?!#).*"},
                {"key": "#####", "value": "(?<=\\n)(?<!#)##### (?!#).*|(?<=^)(?<!#)##### (?!#).*"},
                {"key": "######", "value": "(?<=\\n)(?<!#)###### (?!#).*|(?<=^)(?<!#)###### (?!#).*"},
                {"key": "-", "value": "(?<! )- .*"},
                {"key": _("space"), "value": "(?<! ) (?! )"},
                {"key": _("semicolon"), "value": "(?<!；)；(?!；)"},
                {"key": _("comma"), "value": "(?<!，)，(?!，)"},
                {"key": _("period"), "value": "(?<!。)。(?!。)"},
                {"key": _("enter"), "value": "(?<!\\n)\\n(?!\\n)"},
                {"key": _("blank line"), "value": "(?<!\\n)\\n\\n(?!\\n)"},
            ]

    class Batch(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        user_id = serializers.UUIDField(required=False, label=_("user id"), allow_null=True)

        def validate_document_ids(self, instance: Dict, field_name="id_list", *, lock=False) -> List[str]:
            document_ids = [str(document_id) for document_id in instance.get(field_name) or []]
            if not document_ids:
                raise AppApiException(500, _("Document id list cannot be empty"))
            resource_type = instance.get("resource_type") or DocumentResourceType.DOCUMENT
            if resource_type not in DocumentResourceType.values:
                raise AppApiException(500, _("Unsupported document resource type"))
            documents = QuerySet(Document).filter(
                id__in=document_ids,
                knowledge_id=self.initial_data["knowledge_id"],
                resource_type=resource_type,
            )
            if lock:
                documents = documents.select_for_update().order_by("id")
            matched_ids = {str(document_id) for document_id in documents.values_list("id", flat=True)}
            if matched_ids != set(document_ids):
                raise AppApiException(500, _("Document does not belong to the requested resource type"))
            return document_ids

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))

        @staticmethod
        def link_file(documents, validated, knowledge_id, user_id):
            documents_by_source = defaultdict(list)
            for document, instance in zip(documents, validated, strict=True):
                if source_id := instance.get("source_file_id"):
                    documents_by_source[source_id].append(document)
            if not documents_by_source:
                return
            # Lock each upload once, even when thousands of documents share the same archive.
            sources = {
                file.id: file
                for file in File.objects.select_for_update().filter(id__in=documents_by_source).order_by("id")
            }
            transferred, copies = [], []
            for source_id, documents in documents_by_source.items():
                source = validate_knowledge_source_file(sources.get(source_id), knowledge_id, user_id)
                meta = dict(source.meta or {})
                if source.storage_type == "seaweedfs":
                    meta["seaweedfs_key"] = source.oss_key
                for document in documents:
                    if source.source_type != FileSourceType.DOCUMENT:
                        # The first owner inherits the original row. Further owners share only the stored bytes.
                        source.source_type = FileSourceType.DOCUMENT
                        source.source_id = str(document.id)
                        transferred.append(source)
                        linked = source
                    else:
                        linked = File(
                            file_name=source.file_name,
                            file_size=source.file_size,
                            sha256_hash=source.sha256_hash,
                            source_type=FileSourceType.DOCUMENT,
                            source_id=str(document.id),
                            storage_type=source.storage_type,
                            loid=source.loid,
                            meta=meta,
                        )
                        copies.append(linked)
                    document.meta["source_file_id"] = str(linked.id)
            File.objects.bulk_update(transferred, ["source_type", "source_id"], batch_size=500)
            File.objects.bulk_create(copies, batch_size=1000)

        @staticmethod
        def post_embedding(document_list, knowledge_id, workspace_id):
            for document_dict in document_list:
                DocumentSerializers.Operate(
                    data={
                        "knowledge_id": knowledge_id,
                        "document_id": document_dict.get("id"),
                        "workspace_id": workspace_id,
                    }
                ).refresh()
            return document_list

        def _insert_documents(self, instance_list, validated):
            knowledge_id = self.data["knowledge_id"]
            documents = []
            paragraphs_by_visual_strategy = defaultdict(list)
            title_questions = []
            problem_paragraphs = []
            for instance in instance_list:
                models = DocumentSerializers.Create.get_document_paragraph_model(
                    knowledge_id, self.data.get("user_id"), instance
                )
                document = models["document"]
                documents.append(document)
                # Every document here is new, so its positions always start at one.
                paragraphs = models["paragraph_model_list"]
                for position, paragraph in enumerate(paragraphs, 1):
                    paragraph.position = position
                if document.doc_strategy["index"]["title_as_question"]:
                    explicit = {
                        (item.paragraph_id, item.problem_content) for item in models["problem_paragraph_object_list"]
                    }
                    for paragraph in paragraphs:
                        title = (paragraph.title or "").strip()[:256]
                        if title and (str(paragraph.id), title) not in explicit:
                            title_questions.append(
                                ProblemParagraphObject(knowledge_id, document.id, str(paragraph.id), title)
                            )
                visual = (document.visual_strategy_hash, document.doc_strategy["visual"]["enabled"])
                paragraphs_by_visual_strategy[visual].extend(paragraphs)
                problem_paragraphs.extend(models["problem_paragraph_object_list"])

            self.link_file(documents, validated, knowledge_id, self.data.get("user_id"))
            # Keep explicit questions separate so a later title edit only removes generated mappings.
            problems, mappings = ProblemParagraphManage(
                problem_paragraphs + title_questions, knowledge_id
            ).to_problem_model_list()
            for mapping in mappings[len(problem_paragraphs) :]:
                mapping.meta = {"index_source": "paragraph_title"}
            QuerySet(Document).bulk_create(documents, batch_size=1000)
            for (visual_hash, enabled), paragraphs in paragraphs_by_visual_strategy.items():
                sync_paragraph_assets(
                    paragraphs,
                    visual_hash,
                    create_with_asset_status=AssetProcessStatus.PENDING if enabled else AssetProcessStatus.SKIPPED,
                )
            bulk_create_in_batches(Problem, problems, batch_size=1000)
            bulk_create_in_batches(ProblemParagraphMapping, mappings, batch_size=1000)
            return documents

        @transaction.atomic
        def import_batch(self, instance_list):
            """Publish jobs for this batch only when its documents, files and paragraphs are visible."""
            self.is_valid(raise_exception=True)
            request = DocumentInstanceSerializer(many=True, data=instance_list)
            request.is_valid(raise_exception=True)
            documents = self._insert_documents(instance_list, request.validated_data)
            ids = [str(document.id) for document in documents]
            model_id = Knowledge.objects.values_list("embedding_model_id", flat=True).get(id=self.data["knowledge_id"])
            saved = Document.objects.filter(id__in=ids)
            ListenerManagement.update_status(saved, TaskType.EMBEDDING, State.PENDING)
            ListenerManagement.update_status(
                Paragraph.objects.filter(document_id__in=ids), TaskType.EMBEDDING, State.PENDING
            )
            ListenerManagement.get_aggregation_document_status_by_query_set(saved)()
            for document in documents:
                document_id = str(document.id)
                task = embedding_by_document.signature(
                    headers={EMBEDDING_GENERATION: document.meta.get(EMBEDDING_GENERATION)}
                )
                transaction.on_commit(
                    partial(
                        _enqueue_sync_embedding,
                        task,
                        (document_id, model_id, [State.PENDING.value]),
                        document_id,
                    ),
                    robust=True,
                )

        @post(post_function=post_embedding)
        @transaction.atomic
        def batch_save(self, instance_list: List[Dict], with_valid=True, *, allow_background=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            request = DocumentInstanceSerializer(many=True, data=instance_list)
            request.is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            knowledge_id = self.data.get("knowledge_id")
            # The preview endpoint posts edited paragraphs, so reparsing the archive would lose edits.
            if (
                allow_background
                and len(instance_list) > IMPORT_BATCH_SIZE
                and all(item.get("source_file_id") and item.get("doc_strategy") for item in request.validated_data)
            ):
                source_ids = list(dict.fromkeys(item["source_file_id"] for item in request.validated_data))
                if File.objects.filter(id__in=source_ids, file_name__iendswith=".zip").exists():
                    DocumentSerializers.Create(data=self.data)._get_uploaded_files(source_ids)
                    submit_document_import(dict(self.data), source_ids, previews=instance_list)
                    return [], knowledge_id, workspace_id
            documents = self._insert_documents(instance_list, request.validated_data)
            if not documents:
                return [], knowledge_id, workspace_id
            query_set = QuerySet(Document).filter(id__in=[d.id for d in documents])
            return (
                native_search(
                    {
                        "document_custom_sql": query_set,
                        "order_by_query": QuerySet(Document).order_by("-create_time", "id"),
                    },
                    select_string=get_file_content(
                        os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "list_document.sql")
                    ),
                    with_search_one=False,
                ),
                knowledge_id,
                workspace_id,
            )

        def batch_sync(self, instance: Dict, with_valid=True):
            if with_valid:
                BatchSerializer(data=instance).is_valid(raise_exception=True)
                self.is_valid(raise_exception=True)
            document_ids = self.validate_document_ids(instance)
            # 异步同步
            work_thread_pool.submit(
                lambda doc_ids: [
                    DocumentSerializers.Sync(
                        data={
                            "document_id": doc_id,
                            "knowledge_id": self.data.get("knowledge_id"),
                            "workspace_id": self.data.get("workspace_id"),
                        }
                    ).sync()
                    for doc_id in doc_ids
                ],
                document_ids,
            )
            return True

        @transaction.atomic
        def batch_delete(self, instance: Dict, with_valid=True):
            if with_valid:
                BatchSerializer(data=instance).is_valid(raise_exception=True)
                self.is_valid(raise_exception=True)
            document_id_list = self.validate_document_ids(instance, lock=True)
            delete_document_data(document_id_list, knowledge_id=self.initial_data["knowledge_id"])
            return True

        @transaction.atomic
        def batch_cancel(self, instance: Dict, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
                BatchCancelInstanceSerializer(data=instance).is_valid(raise_exception=True)
            document_id_list = self.validate_document_ids(instance, lock=True)
            ListenerManagement.update_status(
                QuerySet(Paragraph)
                .annotate(
                    reversed_status=Reverse("status"),
                    task_type_status=Substr("reversed_status", TaskType(instance.get("type")).value, 1),
                )
                .filter(task_type_status__in=[State.PENDING.value, State.STARTED.value])
                .filter(knowledge_id=self.data["knowledge_id"], document_id__in=document_id_list)
                .values("id"),
                TaskType(instance.get("type")),
                State.REVOKE,
            )
            ListenerManagement.update_status(
                QuerySet(Document)
                .annotate(
                    reversed_status=Reverse("status"),
                    task_type_status=Substr("reversed_status", TaskType(instance.get("type")).value, 1),
                )
                .filter(task_type_status__in=[State.PENDING.value, State.STARTED.value])
                .filter(knowledge_id=self.data["knowledge_id"], id__in=document_id_list)
                .values("id"),
                TaskType(instance.get("type")),
                State.REVOKE,
            )

        @transaction.atomic
        def batch_edit_hit_handling(self, instance: Dict, with_valid=True):
            if with_valid:
                BatchSerializer(data=instance).is_valid(raise_exception=True)
                hit_handling_method = instance.get("hit_handling_method")
                if hit_handling_method is None:
                    raise AppApiException(500, _("Hit handling method is required"))
                if hit_handling_method != "optimization" and hit_handling_method != "directly_return":
                    raise AppApiException(500, _("The hit processing method must be directly_return|optimization"))
                self.is_valid(raise_exception=True)
            document_id_list = self.validate_document_ids(instance, lock=True)
            hit_handling_method = instance.get("hit_handling_method")
            directly_return_similarity = instance.get("directly_return_similarity")
            update_dict = {"hit_handling_method": hit_handling_method}
            if directly_return_similarity is not None:
                update_dict["directly_return_similarity"] = directly_return_similarity
            documents = QuerySet(Document).filter(knowledge_id=self.data["knowledge_id"], id__in=document_id_list)
            documents.update(**update_dict)
            allow_download = instance.get("allow_download")
            if allow_download is not None:
                # 我需要修改meta meta是存在Document的字段 是一个json字段 但是allow_download可能不存在
                documents.update(
                    meta=Func(
                        F("meta"),
                        Value(["allow_download"]),
                        Value(json.dumps(allow_download)),  # 转成 "true"/"false"
                        Value(True),  # create_missing = true
                        function="jsonb_set",
                        output_field=JSONField(),
                    )
                )

        def batch_refresh(self, instance: Dict, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            document_id_list = self.validate_document_ids(instance)
            state_list = instance.get("state_list")
            knowledge_id = self.data.get("knowledge_id")
            for document_id in document_id_list:
                DocumentSerializers.Operate(data={"knowledge_id": knowledge_id, "document_id": document_id}).refresh(
                    state_list, ignore_queued=True
                )

        def batch_tokenize(self, instance: Dict, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            document_id_list = self.validate_document_ids(instance)
            state_list = instance.get("state_list")
            knowledge_id = self.data.get("knowledge_id")
            for document_id in document_id_list:
                try:
                    DocumentSerializers.Operate(
                        data={"knowledge_id": knowledge_id, "document_id": document_id}
                    ).tokenize(state_list)
                except AlreadyQueued:
                    pass

        @transaction.atomic
        def batch_add_tag(self, instance: Dict, with_valid=True):
            if with_valid:
                request_serializer = DocumentBatchAddTagSerializer(data=instance)
                request_serializer.is_valid(raise_exception=True)
                instance = request_serializer.validated_data
                self.is_valid(raise_exception=True)
            document_id_list = self.validate_document_ids(instance, "document_ids", lock=True)
            tag_id_list = instance["tag_ids"]
            _lock_document_tags(self.data["knowledge_id"], tag_id_list)
            # 批量查询已存在的标签关联关系
            existing_relations = {
                (str(doc_id), str(tag_id))
                for doc_id, tag_id in QuerySet(DocumentTag)
                .filter(document_id__in=document_id_list, tag_id__in=tag_id_list)
                .values_list("document_id", "tag_id")
            }

            new_relations = []
            for doc_id in document_id_list:
                for tag_id in tag_id_list:
                    relation_key = (str(doc_id), str(tag_id))

                    # 既检查数据库中已存在的，也检查本次即将创建的
                    if relation_key not in existing_relations:
                        new_relations.append(
                            DocumentTag(
                                id=uuid.uuid7(),
                                document_id=doc_id,
                                tag_id=tag_id,
                            )
                        )
                        existing_relations.add(relation_key)

            if new_relations:
                QuerySet(DocumentTag).bulk_create(new_relations)

        @staticmethod
        def get_export_documents(knowledge_id, document_ids):
            selected = QuerySet(Document).filter(knowledge_id=knowledge_id, id__in=document_ids)
            documents = {str(doc.id): doc for doc in selected}
            return [documents[key] for key in dict.fromkeys(map(str, document_ids)) if key in documents]

        def _export_data(self, instance, with_valid):
            if with_valid:
                BatchSerializer(data=instance).is_valid(raise_exception=True)
                self.is_valid(raise_exception=True)
            document_ids = self.validate_document_ids(instance)
            return DocumentSerializers.Operate._export_data(self.data["knowledge_id"], document_ids)

        def batch_export(self, instance: Dict, with_valid=True):
            workbook, _, _ = self._export_data(instance, with_valid)
            response = HttpResponse(content_type="application/vnd.ms-excel")
            workbook.save(response)
            return response

        def batch_export_zip(self, instance: Dict, with_valid=True):
            workbook, paragraphs, _ = self._export_data(instance, with_valid)
            knowledge = QuerySet(Knowledge).get(id=self.data["knowledge_id"])
            safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", knowledge.name).strip(" .") or "knowledge"
            response = HttpResponse(content_type="application/zip")
            DocumentSerializers.Operate._write_zip(response, workbook, paragraphs, knowledge.id, f"{safe_name}.xlsx")
            return response

    class BatchGenerateRelated(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))

        def batch_generate_related(self, instance: Dict, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            data = DocumentBatchGenerateRelatedSerializer(data=instance).for_workspace(self.data["workspace_id"])
            document_id_list = [str(document_id) for document_id in data["document_id_list"]]
            resource_type = data["resource_type"]
            valid_ids = {
                str(document_id)
                for document_id in QuerySet(Document)
                .filter(
                    id__in=document_id_list,
                    knowledge_id=self.data.get("knowledge_id"),
                    resource_type=resource_type,
                )
                .values_list("id", flat=True)
            }
            if valid_ids != set(document_id_list):
                raise AppApiException(500, _("Document does not belong to the requested resource type"))
            state_list = data["state_list"]
            ListenerManagement.update_status(
                QuerySet(Document).filter(id__in=document_id_list), TaskType.GENERATE_PROBLEM, State.PENDING
            )
            ListenerManagement.update_status(
                QuerySet(Paragraph)
                .annotate(
                    reversed_status=Reverse("status"),
                    task_type_status=Substr("reversed_status", TaskType.GENERATE_PROBLEM.value, 1),
                )
                .filter(task_type_status__in=state_list, document_id__in=document_id_list)
                .values("id"),
                TaskType.GENERATE_PROBLEM,
                State.PENDING,
            )
            ListenerManagement.get_aggregation_document_status_by_query_set(
                QuerySet(Document).filter(id__in=document_id_list)
            )()
            failed = False
            for document_id in document_id_list:
                try:
                    generate_related_by_document_id.delay(
                        document_id,
                        data["model_id"],
                        data["model_params_setting"],
                        data["prompt"],
                        [State.PENDING.value],
                        knowledge_id=self.data["knowledge_id"],
                    )
                except AlreadyQueued:
                    continue
                except Exception:
                    fail_generation_dispatch(self.data["knowledge_id"], document_id)
                    failed = True
            if failed:
                raise AppApiException(
                    500,
                    _("Some documents could not be queued for question generation. Please retry the failed documents."),
                )

    class Tags(TagSerializers.Query):
        document_id = serializers.UUIDField(required=True, label=_("document id"))

        def list(self):
            tags = self.get_tag_queryset()
            document = Document.objects.filter(
                id=self.validated_data["document_id"], knowledge_id=self.validated_data["knowledge_id"]
            )
            if not document.exists():
                raise AppApiException(500, _("Document id does not exist"))

            # 获取所有标签，按创建时间排序保持稳定顺序
            tags = (
                tags.filter(id__in=DocumentTag.objects.filter(document__in=document).values("tag_id"))
                .values("key", "value", "id", "create_time", "update_time")
                .order_by("create_time", "key", "value")
            )

            # 按key分组
            grouped_tags = defaultdict(list)
            for tag in tags:
                grouped_tags[tag["key"]].append(
                    {
                        "id": tag["id"],
                        "value": tag["value"],
                        "create_time": tag["create_time"],
                        "update_time": tag["update_time"],
                    }
                )

            # 转换为期望的格式，保持key的顺序
            result = []
            # 按key排序以确保结果顺序一致
            for key in sorted(grouped_tags.keys()):
                values = grouped_tags[key]
                # 按创建时间对values进行排序
                values.sort(key=lambda x: x["create_time"])
                result.append(
                    {
                        "key": key,
                        "values": values,
                    }
                )

            return result

    class AddTags(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        tag_ids = serializers.ListField(
            required=True, label=_("tag ids"), child=serializers.UUIDField(required=True, label=_("tag id"))
        )

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))
            if (
                not QuerySet(Document)
                .select_for_update()
                .filter(id=self.data.get("document_id"), knowledge_id=self.data.get("knowledge_id"))
                .exists()
            ):
                raise AppApiException(500, _("Document id does not exist"))

        @transaction.atomic
        def add_tags(self):
            self.is_valid(raise_exception=True)
            document_id = self.data.get("document_id")
            tag_ids = self.data.get("tag_ids")
            _lock_document_tags(self.data["knowledge_id"], tag_ids)
            existing_tag_ids = set(
                str(tag_id)
                for tag_id in QuerySet(DocumentTag)
                .filter(document_id=document_id, tag_id__in=tag_ids)
                .values_list("tag_id", flat=True)
            )
            new_tags = [
                DocumentTag(id=uuid.uuid7(), document_id=document_id, tag_id=tag_id)
                for tag_id in set(tag_ids)
                if tag_id not in existing_tag_ids
            ]
            if new_tags:
                QuerySet(DocumentTag).bulk_create(new_tags)

    class DeleteTags(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        tag_ids = serializers.ListField(
            required=True, label=_("tag ids"), child=serializers.UUIDField(required=True, label=_("tag id"))
        )

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))
            if (
                not QuerySet(Document)
                .filter(id=self.data.get("document_id"), knowledge_id=self.data.get("knowledge_id"))
                .exists()
            ):
                raise AppApiException(500, _("Document id does not exist"))

        @transaction.atomic
        def delete_tags(self):
            self.is_valid(raise_exception=True)
            document_id = self.data.get("document_id")
            tag_ids = self.data.get("tag_ids")
            _lock_document_tags(self.data["knowledge_id"], tag_ids)
            QuerySet(DocumentTag).filter(document_id=document_id, tag_id__in=tag_ids).delete()

    class DeleteDocsTag(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        tag_id = serializers.UUIDField(required=True, label=_("tag id"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))
            if (
                not QuerySet(Tag)
                .filter(id=self.data.get("tag_id"), knowledge_id=self.data.get("knowledge_id"))
                .exists()
            ):
                raise AppApiException(500, _("Tag id does not exist"))

        @transaction.atomic
        def batch_delete_docs_tag(self, instance, with_valid=True):
            if with_valid:
                BatchSerializer(data=instance).is_valid(raise_exception=True)
                self.is_valid(raise_exception=True)
            knowledge_id = self.data.get("knowledge_id")
            tag_id = self.data.get("tag_id")
            doc_id_list = instance.get("id_list")

            documents = Document.objects.select_for_update().filter(id__in=doc_id_list, knowledge_id=knowledge_id)
            if len(documents.order_by("id").values_list("id", flat=True)) != len(doc_id_list):
                raise AppApiException(500, _("Document id does not belong to current knowledge"))

            DocumentTag.objects.filter(document_id__in=doc_id_list, tag_id=tag_id).delete()

            return True

    class ReplaceSourceFile(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        file = UploadedFileField(required=True, label=_("file"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            knowledge = query_set.first()
            if knowledge is None:
                raise AppApiException(500, _("Knowledge id does not exist"))
            validate_knowledge_file_size(knowledge, [self.data.get("file")])
            document = (
                QuerySet(Document)
                .filter(id=self.data.get("document_id"), knowledge_id=self.data.get("knowledge_id"))
                .first()
            )
            if document is None:
                raise AppApiException(500, _("Document id does not exist"))

            if document.resource_type == DocumentResourceType.IMAGE:
                from knowledge.services.image_documents import ImageDocumentService

                file = self.data.get("file")
                file.name = ImageDocumentService._validate_image(file, knowledge)

        @transaction.atomic
        def replace(self):
            self.is_valid(raise_exception=True)
            file = self.data.get("file")
            source_file = (
                QuerySet(File).filter(source_id=self.data["document_id"], source_type=FileSourceType.DOCUMENT).first()
            )

            if not source_file:
                # 不存在手动关联一个文档
                new_source_file_id = uuid.uuid7()
                new_source_file = File(
                    id=new_source_file_id,
                    file_name=file.name,
                    source_type=FileSourceType.DOCUMENT,
                    source_id=self.data.get("document_id"),
                )
                new_source_file.save(file.read())
                # 更新Document的meta字段
                QuerySet(Document).filter(id=self.data.get("document_id")).update(
                    meta=Func(
                        F("meta"),
                        Value(["source_file_id"]),
                        Value(json.dumps(str(new_source_file_id))),
                        Value(True),  # create_missing = true
                        function="jsonb_set",
                        output_field=JSONField(),
                    )
                )
            else:
                # 获取原文件的sha256_hash
                original_hash = source_file.sha256_hash

                # 读取新文件内容
                file_content = file.read()

                QuerySet(File).filter(
                    sha256_hash=original_hash,
                    source_id__in=[self.data.get("knowledge_id"), self.data.get("document_id")],
                ).update(file_name=file.name)

                # 查找所有具有相同sha256_hash的文件
                files_to_update = QuerySet(File).filter(
                    sha256_hash=original_hash,
                    source_id__in=[self.data.get("knowledge_id"), self.data.get("document_id")],
                )

                # 更新所有相同hash的文件
                for file_obj in files_to_update:
                    file_obj.save(file_content)

            return True


class FileBufferHandle:
    buffer = None

    def get_buffer(self, file):
        if self.buffer is None:
            self.buffer = file.read()
        return self.buffer
