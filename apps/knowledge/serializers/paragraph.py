# coding=utf-8

from typing import Dict

import uuid_utils.compat as uuid
from celery_once import AlreadyQueued
from common.chunk import text_to_chunk
from common.db.search import page_search
from common.event.listener_manage import ListenerManagement
from common.exception.app_exception import AppUnauthorizedFailed, AppApiException, NotFound404
from common.utils.common import post
from django.db import transaction
from django.db.models import Count, F, QuerySet
from django.db.models.functions import Now
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from knowledge.models import (
    ContentOrigin,
    Document,
    Knowledge,
    Paragraph,
    LocalState,
    Problem,
    ProblemParagraphMapping,
    SourceType,
    SyncState,
    State,
    TaskType,
)
from knowledge.services.document_strategy import stable_hash
from knowledge.services.paragraph_assets import sync_edited_paragraph_assets, validate_paragraph_file_references
from knowledge.services.paragraph_files import migrate_paragraph_files
from knowledge.serializers.common import (
    BatchSerializer,
    ProblemParagraphManage,
    ProblemParagraphObject,
    RelatedQuestionsConfigSerializer,
    get_embedding_model_id_by_knowledge_id,
    update_document_char_length,
)
from knowledge.serializers.problem import ProblemInstanceSerializer, ProblemSerializer, ProblemSerializers
from knowledge.task.embedding import (
    delete_embedding_by_paragraph,
    delete_embedding_by_paragraph_ids,
    delete_embedding_by_source,
    disable_embedding_by_paragraph,
    embedding_by_paragraph,
    embedding_by_problem,
    enable_embedding_by_paragraph,
    update_embedding_document_id,
)
from knowledge.task.embedding import (
    embedding_by_problem as embedding_by_problem_task,
)
from knowledge.task.generate import generate_related_by_paragraph_id_list


def _lock_paragraph_documents(*document_ids):
    # Match incremental sync's document-first lock order, including moves in opposite directions.
    list(Document.objects.select_for_update().filter(id__in=document_ids).order_by("id").values_list("id", flat=True))


class NullCharacterStrippedCharField(serializers.CharField):
    def run_validation(self, data=serializers.empty):
        # CharField checks allow_blank before calling to_internal_value.
        if isinstance(data, str):
            data = data.replace("\x00", "")
        return super().run_validation(data)


class ParagraphSerializer(serializers.ModelSerializer):
    assets = serializers.SerializerMethodField()

    @staticmethod
    def get_assets(obj):
        return list(
            obj.assets.order_by("position").values(
                "id",
                "file_id",
                "position",
                "caption",
                "ocr_text",
                "description",
                "hit_num",
                "last_hit_time",
                "process_status",
                "process_error",
                "sync_state",
            )
        )

    class Meta:
        model = Paragraph
        fields = [
            "id",
            "content",
            "is_active",
            "document_id",
            "title",
            "create_time",
            "update_time",
            "position",
            "hit_num",
            "last_hit_time",
            "content_schema",
            "assets",
            "origin",
            "local_state",
            "sync_state",
        ]
        read_only_fields = ["hit_num", "last_hit_time"]


class ParagraphInstanceSerializer(serializers.Serializer):
    """
    段落实例对象
    """

    content = NullCharacterStrippedCharField(
        required=True, label=_("content"), max_length=102400, min_length=1, allow_null=True, allow_blank=True
    )
    title = NullCharacterStrippedCharField(
        required=False, max_length=256, label=_("section title"), allow_null=True, allow_blank=True
    )
    problem_list = ProblemInstanceSerializer(required=False, many=True)
    is_active = serializers.BooleanField(required=False, label=_("Is active"))


class EditParagraphSerializers(serializers.Serializer):
    title = NullCharacterStrippedCharField(
        required=False, max_length=256, label=_("section title"), allow_null=True, allow_blank=True
    )
    content = NullCharacterStrippedCharField(
        required=False, max_length=102400, allow_null=True, allow_blank=True, label=_("section title")
    )
    problem_list = ProblemInstanceSerializer(required=False, many=True)


class ParagraphBatchGenerateRelatedSerializer(RelatedQuestionsConfigSerializer):
    paragraph_id_list = serializers.ListField(
        required=True, label=_("paragraph id list"), child=serializers.UUIDField(required=True, label=_("paragraph id"))
    )
    prompt = serializers.CharField(
        required=True, label=_("prompt"), max_length=102400, allow_null=True, allow_blank=True, trim_whitespace=False
    )


class ParagraphSerializers(serializers.Serializer):
    title = NullCharacterStrippedCharField(
        required=False, max_length=256, label=_("section title"), allow_null=True, allow_blank=True
    )
    content = NullCharacterStrippedCharField(required=True, max_length=102400, label=_("section title"))

    class Problem(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        paragraph_id = serializers.UUIDField(required=True, label=_("paragraph id"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise NotFound404(404, _("Knowledge id does not exist"))
            if (
                not QuerySet(Paragraph)
                .filter(
                    id=self.data.get("paragraph_id"),
                    document_id=self.data.get("document_id"),
                    knowledge_id=self.data.get("knowledge_id"),
                )
                .exclude(local_state=LocalState.DELETED)
                .exists()
            ):
                raise AppApiException(500, _("Paragraph id does not exist"))

        def list(self, with_valid=False):
            """
            获取问题列表
            :param with_valid: 是否校验
            :return: 问题列表
            """
            if with_valid:
                self.is_valid(raise_exception=True)
            problem_paragraph_mapping = QuerySet(ProblemParagraphMapping).filter(
                knowledge_id=self.data.get("knowledge_id"), paragraph_id=self.data.get("paragraph_id")
            )
            return [
                ProblemSerializer(row).data
                for row in QuerySet(Problem).filter(id__in=[row.problem_id for row in problem_paragraph_mapping])
            ]

        @transaction.atomic
        def save(self, instance: Dict, with_valid=True, with_embedding=True, embedding_by_problem=None):
            if with_valid:
                self.is_valid()
                ProblemInstanceSerializer(data=instance).is_valid(raise_exception=True)
            problem = (
                QuerySet(Problem)
                .filter(knowledge_id=self.data.get("knowledge_id"), content=instance.get("content"))
                .first()
            )
            if problem is None:
                problem = Problem(
                    id=uuid.uuid7(), knowledge_id=self.data.get("knowledge_id"), content=instance.get("content")
                )
                problem.save()
            if (
                QuerySet(ProblemParagraphMapping)
                .filter(
                    knowledge_id=self.data.get("knowledge_id"),
                    problem_id=problem.id,
                    paragraph_id=self.data.get("paragraph_id"),
                )
                .exists()
            ):
                raise AppApiException(500, _("Already associated, please do not associate again"))
            problem_paragraph_mapping = ProblemParagraphMapping(
                id=uuid.uuid7(),
                problem_id=problem.id,
                document_id=self.data.get("document_id"),
                paragraph_id=self.data.get("paragraph_id"),
                knowledge_id=self.data.get("knowledge_id"),
            )
            problem_paragraph_mapping.save()
            model_id = get_embedding_model_id_by_knowledge_id(self.data.get("knowledge_id"))
            if with_embedding:
                embedding_by_problem_task(
                    {
                        "text": problem.content,
                        "is_active": True,
                        "source_type": SourceType.PROBLEM,
                        "source_id": problem_paragraph_mapping.id,
                        "document_id": self.data.get("document_id"),
                        "paragraph_id": self.data.get("paragraph_id"),
                        "knowledge_id": self.data.get("knowledge_id"),
                    },
                    model_id,
                )

            return ProblemSerializers.Operate(
                data={
                    "workspace_id": self.data.get("workspace_id"),
                    "knowledge_id": self.data.get("knowledge_id"),
                    "problem_id": problem.id,
                }
            ).one(with_valid=True)

    class Operate(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        # 段落id
        paragraph_id = serializers.UUIDField(required=True, label=_("paragraph id"))
        # 知识库id
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        # 文档id
        document_id = serializers.UUIDField(required=True, label=_("document id"))

        def is_valid(self, *, raise_exception=True, lock_document=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise NotFound404(404, _("Knowledge id does not exist"))
            if lock_document:
                _lock_paragraph_documents(self.data["document_id"])
            if (
                not QuerySet(Paragraph)
                .filter(
                    id=self.data.get("paragraph_id"),
                    document_id=self.data.get("document_id"),
                    knowledge_id=self.data.get("knowledge_id"),
                )
                .exists()
            ):
                raise AppApiException(500, _("Paragraph id does not exist"))

        @staticmethod
        def post_embedding(paragraph, instance, knowledge_id):
            # 标题和正文都会进入索引，修改后需要重新向量化，启用状态随之写入
            is_text_changed = any(instance.get(key) is not None for key in ["title", "content"])
            if instance.get("is_active") is not None and not is_text_changed:
                (enable_embedding_by_paragraph if instance.get("is_active") else disable_embedding_by_paragraph)(
                    paragraph.get("id")
                )

            else:
                model_id = get_embedding_model_id_by_knowledge_id(knowledge_id)
                embedding_by_paragraph(paragraph.get("id"), model_id)
            return paragraph

        @post(post_embedding)
        @transaction.atomic
        def edit(self, instance: Dict):
            self.is_valid(lock_document=True)
            EditParagraphSerializers(data=instance).is_valid(raise_exception=True)
            if instance.get("content") is not None:
                validate_paragraph_file_references(self.data.get("knowledge_id"), [instance["content"]])
            _paragraph = QuerySet(Paragraph).get(id=self.data.get("paragraph_id"))
            update_keys = ["title", "content", "is_active"]
            for update_key in update_keys:
                if update_key in instance and instance.get(update_key) is not None:
                    _paragraph.__setattr__(update_key, instance.get(update_key))

            if instance.get("content") is not None:
                _paragraph.chunks = text_to_chunk(instance.get("content", ""))

            if _paragraph.origin == ContentOrigin.SYNCED and any(key in instance for key in ["title", "content"]):
                _paragraph.local_state = LocalState.MODIFIED

            if "problem_list" in instance:
                update_problem_list = list(
                    filter(lambda row: "id" in row and row.get("id") is not None, instance.get("problem_list"))
                )

                create_problem_list = list(filter(lambda row: row.get("id") is None, instance.get("problem_list")))

                # 问题集合
                problem_list = QuerySet(Problem).filter(paragraph_id=self.data.get("paragraph_id"))

                # 校验前端 携带过来的id
                for update_problem in update_problem_list:
                    if not set([str(row.id) for row in problem_list]).__contains__(update_problem.get("id")):
                        raise AppApiException(500, _("Problem id does not exist"))
                # 对比需要删除的问题
                delete_problem_list = (
                    list(
                        filter(
                            lambda row: (
                                not [str(update_row.get("id")) for update_row in update_problem_list].__contains__(
                                    str(row.id)
                                )
                            ),
                            problem_list,
                        )
                    )
                    if len(update_problem_list) > 0
                    else []
                )
                # 删除问题
                QuerySet(Problem).filter(id__in=[row.id for row in delete_problem_list]).delete() if len(
                    delete_problem_list
                ) > 0 else None
                # 插入新的问题
                QuerySet(Problem).bulk_create(
                    [
                        Problem(
                            id=uuid.uuid7(),
                            content=p.get("content"),
                            paragraph_id=self.data.get("paragraph_id"),
                            knowledge_id=self.data.get("knowledge_id"),
                            document_id=self.data.get("document_id"),
                        )
                        for p in create_problem_list
                    ]
                ) if len(create_problem_list) else None

                # 修改问题集合
                QuerySet(Problem).bulk_update(
                    [Problem(id=row.get("id"), content=row.get("content")) for row in update_problem_list], ["content"]
                ) if len(update_problem_list) > 0 else None

            _paragraph.save()
            if instance.get("content") is not None:
                sync_edited_paragraph_assets(_paragraph)
            update_document_char_length(self.data.get("document_id"))
            return self.one(), instance, self.data.get("knowledge_id")

        def get_problem_list(self):
            ProblemParagraphMapping(ProblemParagraphMapping)
            problem_paragraph_mapping = QuerySet(ProblemParagraphMapping).filter(
                paragraph_id=self.data.get("paragraph_id")
            )
            if len(problem_paragraph_mapping) > 0:
                return [
                    ProblemSerializer(problem).data
                    for problem in QuerySet(Problem).filter(
                        id__in=[ppm.problem_id for ppm in problem_paragraph_mapping]
                    )
                ]
            return []

        def one(self, with_valid=False):
            if with_valid:
                self.is_valid(raise_exception=True)
            return {
                **ParagraphSerializer(QuerySet(model=Paragraph).get(id=self.data.get("paragraph_id"))).data,
                "problem_list": self.get_problem_list(),
            }

        @transaction.atomic
        def delete(self, with_valid=False):
            if with_valid:
                self.is_valid(raise_exception=True, lock_document=True)
            else:
                _lock_paragraph_documents(self.data["document_id"])
            paragraph_id = self.data.get("paragraph_id")
            paragraph = Paragraph.objects.filter(id=paragraph_id, document_id=self.data["document_id"]).first()
            if paragraph is None:
                return
            if paragraph.origin == ContentOrigin.SYNCED:
                paragraph.local_state = LocalState.DELETED
                paragraph.is_active = False
                paragraph.save(update_fields=["local_state", "is_active", "update_time"])
            else:
                Paragraph.objects.filter(id=paragraph_id).delete()
                delete_problems_and_mappings([paragraph_id])

            update_document_char_length(self.data.get("document_id"))
            delete_embedding_by_paragraph(paragraph_id)

    class Create(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label="Workspace ID")
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            if (
                not QuerySet(Document)
                .filter(id=self.data.get("document_id"), knowledge_id=self.data.get("knowledge_id"))
                .exists()
            ):
                raise AppApiException(500, _("The document id is incorrect"))

        @transaction.atomic
        def save(self, instance: Dict, with_valid=True, with_embedding=True):
            if with_valid:
                ParagraphSerializers(data=instance).is_valid(raise_exception=True)
                self.is_valid()
            knowledge_id = self.data.get("knowledge_id")
            document_id = self.data.get("document_id")
            validate_paragraph_file_references(knowledge_id, [instance.get("content")])

            # 先将同一文档中的所有段落位置向下移动一位
            _lock_paragraph_documents(document_id)
            Paragraph.objects.filter(document_id=document_id).update(position=F("position") + 1)

            paragraph_problem_model = self.get_paragraph_problem_model(knowledge_id, document_id, instance)
            paragraph = paragraph_problem_model.get("paragraph")
            problem_paragraph_object_list = paragraph_problem_model.get("problem_paragraph_object_list")
            problem_model_list, problem_paragraph_mapping_list = ProblemParagraphManage(
                problem_paragraph_object_list, knowledge_id
            ).to_problem_model_list()
            # 新加的在最上面
            paragraph.position = 1
            paragraph.save()
            sync_edited_paragraph_assets(paragraph)
            # 调整位置
            if "position" in instance:
                if type(instance["position"]) is not int:
                    instance["position"] = 1
            else:
                instance["position"] = 1

            ParagraphSerializers.AdjustPosition(
                data={
                    "paragraph_id": str(paragraph.id),
                    "knowledge_id": knowledge_id,
                    "document_id": document_id,
                    "workspace_id": self.data.get("workspace_id"),
                }
            ).adjust_position(instance.get("position"))
            # 插入問題
            QuerySet(Problem).bulk_create(problem_model_list) if len(problem_model_list) > 0 else None
            # 插入问题关联关系
            QuerySet(ProblemParagraphMapping).bulk_create(problem_paragraph_mapping_list) if len(
                problem_paragraph_mapping_list
            ) > 0 else None
            # 修改长度
            update_document_char_length(document_id)
            if with_embedding:
                model_id = get_embedding_model_id_by_knowledge_id(knowledge_id)
                embedding_by_paragraph(str(paragraph.id), model_id)
                ListenerManagement.update_status(
                    QuerySet(Document).filter(id=document_id), TaskType.EMBEDDING, State.SUCCESS
                )
                ListenerManagement.get_aggregation_document_status(document_id)()
            return ParagraphSerializers.Operate(
                data={
                    "paragraph_id": str(paragraph.id),
                    "knowledge_id": knowledge_id,
                    "document_id": document_id,
                    "workspace_id": self.data.get("workspace_id"),
                }
            ).one(with_valid=True)

        @staticmethod
        def get_paragraph_problem_model(knowledge_id: str, document_id: str, instance: Dict):
            origin = instance.get("origin", ContentOrigin.MANUAL)
            title = instance.get("title") if "title" in instance else ""
            content = instance.get("content") or ""
            source_key = instance.get("source_key", "")
            source_hash = instance.get("source_hash") or (
                stable_hash({"title": title or "", "content": content}) if origin == ContentOrigin.SYNCED else ""
            )
            paragraph = Paragraph(
                id=uuid.uuid7(),
                document_id=document_id,
                content=content,
                knowledge_id=knowledge_id,
                title=title,
                chunks=text_to_chunk(content, instance.get("child_length", 256)),
                origin=origin,
                source_key=source_key,
                source_hash=source_hash,
                source_snapshot=instance.get("source_snapshot")
                or ({"title": title or "", "content": content} if origin == ContentOrigin.SYNCED else {}),
            )
            problem_paragraph_object_list = [
                ProblemParagraphObject(knowledge_id, document_id, str(paragraph.id), problem.get("content"))
                for problem in (instance.get("problem_list") if "problem_list" in instance else [])
            ]

            return {"paragraph": paragraph, "problem_paragraph_object_list": problem_paragraph_object_list}

        @staticmethod
        def or_get(exists_problem_list, content, knowledge_id):
            exists = [row for row in exists_problem_list if row.content == content]
            if len(exists) > 0:
                return exists[0]
            else:
                return Problem(id=uuid.uuid7(), content=content, knowledge_id=knowledge_id)

    class Query(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        title = serializers.CharField(required=False, label=_("section title"))
        content = serializers.CharField(required=False)

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise NotFound404(404, _("Knowledge id does not exist"))

        def get_query_set(self):
            self.is_valid()
            query_set = QuerySet(model=Paragraph).exclude(local_state=LocalState.DELETED)
            query_set = query_set.filter(
                **{"knowledge_id": self.data.get("knowledge_id"), "document_id": self.data.get("document_id")}
            )
            if "title" in self.data:
                query_set = query_set.filter(**{"title__icontains": self.data.get("title")})
            if "content" in self.data:
                query_set = query_set.filter(**{"content__icontains": self.data.get("content")})
            query_set = query_set.order_by("position", "create_time")
            return query_set

        def list(self):
            return list(map(lambda row: ParagraphSerializer(row).data, self.get_query_set()))

        def page(self, current_page, page_size):
            query_set = self.get_query_set()
            return page_search(current_page, page_size, query_set, lambda row: ParagraphSerializer(row).data)

    class Association(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        problem_id = serializers.UUIDField(required=True, label=_("problem id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        paragraph_id = serializers.UUIDField(required=True, label=_("paragraph id"))

        def is_valid(self, *, raise_exception=True):
            super().is_valid(raise_exception=True)
            knowledge_id = self.data.get("knowledge_id")
            paragraph_id = self.data.get("paragraph_id")
            problem_id = self.data.get("problem_id")
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))
            if (
                not QuerySet(Paragraph)
                .filter(knowledge_id=knowledge_id, id=paragraph_id)
                .exclude(local_state=LocalState.DELETED)
                .exists()
            ):
                raise AppApiException(500, _("Paragraph does not exist"))
            if not QuerySet(Problem).filter(knowledge_id=knowledge_id, id=problem_id).exists():
                raise AppApiException(500, _("Problem does not exist"))

        def association(self, with_valid=True, with_embedding=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            # 已关联则直接返回
            if (
                QuerySet(ProblemParagraphMapping)
                .filter(
                    knowledge_id=self.data.get("knowledge_id"),
                    document_id=self.data.get("document_id"),
                    paragraph_id=self.data.get("paragraph_id"),
                    problem_id=self.data.get("problem_id"),
                )
                .exists()
            ):
                return True

            problem = QuerySet(Problem).filter(id=self.data.get("problem_id")).first()
            problem_paragraph_mapping = ProblemParagraphMapping(
                id=uuid.uuid7(),
                document_id=self.data.get("document_id"),
                paragraph_id=self.data.get("paragraph_id"),
                knowledge_id=self.data.get("knowledge_id"),
                problem_id=problem.id,
            )
            problem_paragraph_mapping.save()
            if with_embedding:
                model_id = get_embedding_model_id_by_knowledge_id(self.data.get("knowledge_id"))
                embedding_by_problem(
                    {
                        "text": problem.content,
                        "is_active": True,
                        "source_type": SourceType.PROBLEM,
                        "source_id": problem_paragraph_mapping.id,
                        "document_id": self.data.get("document_id"),
                        "paragraph_id": self.data.get("paragraph_id"),
                        "knowledge_id": self.data.get("knowledge_id"),
                    },
                    model_id,
                )

        def un_association(self, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            problem_paragraph_mapping = (
                QuerySet(ProblemParagraphMapping)
                .filter(
                    paragraph_id=self.data.get("paragraph_id"),
                    knowledge_id=self.data.get("knowledge_id"),
                    problem_id=self.data.get("problem_id"),
                )
                .first()
            )
            problem_paragraph_mapping_id = problem_paragraph_mapping.id
            problem_paragraph_mapping.delete()
            delete_embedding_by_source(problem_paragraph_mapping_id)
            return True

    class Batch(serializers.Serializer):
        workspace_id = serializers.CharField(required=False, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))

        @transaction.atomic
        def batch_delete(self, instance: Dict, with_valid=True):
            if with_valid:
                BatchSerializer(data=instance).is_valid(raise_exception=True)
                self.is_valid(raise_exception=True)
            paragraph_id_list = instance.get("id_list")
            knowledge_id = self.data["knowledge_id"]
            document_id = self.data["document_id"]
            if not Document.objects.select_for_update().filter(id=document_id, knowledge_id=knowledge_id).exists():
                raise AppUnauthorizedFailed(403, _("The document id is incorrect"))
            paragraph_query_set = QuerySet(Paragraph).filter(
                id__in=paragraph_id_list, document_id=document_id, knowledge_id=knowledge_id
            )
            paragraphs = list(paragraph_query_set.select_for_update().order_by("id").values_list("id", "origin"))
            if len(paragraphs) != len(paragraph_id_list):
                raise AppUnauthorizedFailed(403, _("Paragraph id does not exist"))
            manual_ids = [paragraph_id for paragraph_id, origin in paragraphs if origin != ContentOrigin.SYNCED]
            paragraph_query_set.filter(origin=ContentOrigin.SYNCED).update(
                local_state=LocalState.DELETED, is_active=False
            )
            paragraph_query_set.filter(id__in=manual_ids).delete()
            delete_problems_and_mappings(manual_ids)
            update_document_char_length(document_id)
            # 删除向量库
            delete_embedding_by_paragraph_ids(paragraph_id_list)
            return True

        @transaction.atomic
        def batch_generate_related(self, instance: Dict, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            data = ParagraphBatchGenerateRelatedSerializer(data=instance).for_workspace(self.data["workspace_id"])
            paragraph_id_list = list(dict.fromkeys(str(item) for item in data["paragraph_id_list"]))
            knowledge_id = self.data.get("knowledge_id")
            document_id = self.data.get("document_id")
            document_queryset = QuerySet(Document).filter(id=document_id, knowledge_id=knowledge_id)
            if not document_queryset.exists():
                raise AppUnauthorizedFailed(403, _("The document id is incorrect"))
            paragraph_queryset = QuerySet(Paragraph).filter(
                id__in=paragraph_id_list, document_id=document_id, knowledge_id=knowledge_id
            )
            if paragraph_queryset.count() != len(paragraph_id_list):
                raise AppUnauthorizedFailed(403, _("Paragraph id does not exist"))
            if not paragraph_id_list:
                return
            ListenerManagement.update_status(document_queryset, TaskType.GENERATE_PROBLEM, State.PENDING)
            ListenerManagement.update_status(paragraph_queryset, TaskType.GENERATE_PROBLEM, State.PENDING)
            ListenerManagement.get_aggregation_document_status(document_id)()
            try:
                generate_related_by_paragraph_id_list.delay(
                    document_id,
                    paragraph_id_list,
                    data["model_id"],
                    data["model_params_setting"],
                    data["prompt"],
                    knowledge_id=knowledge_id,
                )
            except AlreadyQueued:
                raise AppApiException(500, _("The task is being executed, please do not send it again."))

    class Migrate(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        target_knowledge_id = serializers.UUIDField(required=True, label=_("target knowledge id"))
        target_document_id = serializers.UUIDField(required=True, label=_("target document id"))
        paragraph_id_list = serializers.ListField(
            required=True,
            label=_("paragraph id list"),
            child=serializers.UUIDField(required=True, label=_("paragraph id")),
        )

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))
            document_list = QuerySet(Document).filter(
                id__in=[self.data.get("document_id"), self.data.get("target_document_id")],
                **({"knowledge__workspace_id": workspace_id} if workspace_id else {}),
            )
            document_id = self.data.get("document_id")
            target_document_id = self.data.get("target_document_id")
            target_knowledge_id = self.data.get("target_knowledge_id")
            if document_id == target_document_id:
                raise AppApiException(5000, _("The document to be migrated is consistent with the target document"))
            if not any(
                str(document.id) == document_id and str(document.knowledge_id) == self.data.get("knowledge_id")
                for document in document_list
            ):
                raise AppApiException(
                    5000,
                    _("The document id does not exist [{document_id}]").format(document_id=document_id),
                )
            if not any(
                str(document.id) == target_document_id and str(document.knowledge_id) == target_knowledge_id
                for document in document_list
            ):
                raise AppApiException(
                    5000,
                    _("The target document id does not exist [{document_id}]").format(document_id=target_document_id),
                )

        @transaction.atomic
        def migrate(self, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            knowledge_id = self.data.get("knowledge_id")
            target_knowledge_id = self.data.get("target_knowledge_id")
            document_id = self.data.get("document_id")
            target_document_id = self.data.get("target_document_id")
            paragraph_id_list = self.data.get("paragraph_id_list")
            _lock_paragraph_documents(document_id, target_document_id)
            source_paragraphs = (
                Paragraph.objects.select_for_update()
                .filter(knowledge_id=knowledge_id, document_id=document_id, id__in=paragraph_id_list)
                .exclude(local_state=LocalState.DELETED)
                .order_by("position", "id")
            )
            paragraphs = list(source_paragraphs)
            if not paragraphs:
                return
            moved_ids = [paragraph.id for paragraph in paragraphs]
            target_knowledge = QuerySet(Knowledge).filter(id=target_knowledge_id).first()
            if target_knowledge is None:
                raise AppApiException(500, _("Knowledge id does not exist"))
            migrate_paragraph_files(paragraphs, target_document_id, target_knowledge)
            problem_paragraph_mapping_list = QuerySet(ProblemParagraphMapping).filter(paragraph_id__in=moved_ids)
            embedding_model_id = None
            if target_knowledge_id == knowledge_id:
                problem_paragraph_mapping_list.update(document_id=target_document_id)
            else:
                problem_list = QuerySet(Problem).filter(
                    id__in=[
                        problem_paragraph_mapping.problem_id
                        for problem_paragraph_mapping in problem_paragraph_mapping_list
                    ]
                )
                # 目标数据集问题
                target_problem_list = list(
                    QuerySet(Problem).filter(
                        content__in=[problem.content for problem in problem_list], knowledge_id=target_knowledge_id
                    )
                )

                target_handle_problem_list = [
                    self.get_target_knowledge_problem(
                        target_knowledge_id,
                        target_document_id,
                        problem_paragraph_mapping,
                        problem_list,
                        target_problem_list,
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
                    problem_paragraph_mapping_list, ["problem_id", "knowledge_id", "document_id"]
                )
                knowledge = QuerySet(Knowledge).filter(id=knowledge_id).first()
                if target_knowledge.embedding_model_id != knowledge.embedding_model_id:
                    embedding_model_id = str(target_knowledge.embedding_model_id)

            # Source keys and sync snapshots belong to the original document.
            Paragraph.objects.filter(document_id=target_document_id).update(position=F("position") + len(paragraphs))
            source_paragraphs.update(
                knowledge_id=target_knowledge_id,
                document_id=target_document_id,
                origin=ContentOrigin.MANUAL,
                source_key="",
                source_hash="",
                source_snapshot={},
                source_updated_at=None,
                sync_state=SyncState.ACTIVE,
                anchor_paragraph=None,
                placement="before",
                update_time=Now(),
            )
            for position, paragraph in enumerate(paragraphs, 1):
                paragraph.position = position
            Paragraph.objects.bulk_update(paragraphs, ["position"])
            update_embedding_document_id(moved_ids, target_document_id, target_knowledge_id, embedding_model_id)
            update_document_char_length(document_id)
            update_document_char_length(target_document_id)

        @staticmethod
        def get_target_knowledge_problem(
            target_knowledge_id: str,
            target_document_id: str,
            problem_paragraph_mapping,
            source_problem_list,
            target_problem_list,
        ):
            source_problem_list = [
                source_problem
                for source_problem in source_problem_list
                if source_problem.id == problem_paragraph_mapping.problem_id
            ]
            problem_paragraph_mapping.knowledge_id = target_knowledge_id
            problem_paragraph_mapping.document_id = target_document_id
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

    class AdjustPosition(serializers.Serializer):
        workspace_id = serializers.CharField(required=True, label=_("workspace id"))
        knowledge_id = serializers.UUIDField(required=True, label=_("knowledge id"))
        document_id = serializers.UUIDField(required=True, label=_("document id"))
        paragraph_id = serializers.UUIDField(required=True, label=_("paragraph id"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            query_set = QuerySet(Knowledge).filter(id=self.data.get("knowledge_id"))
            if workspace_id:
                query_set = query_set.filter(workspace_id=workspace_id)
            if not query_set.exists():
                raise AppApiException(500, _("Knowledge id does not exist"))

        @transaction.atomic
        def adjust_position(self, new_position):
            """
            调整段落顺序
            :param new_position: 新的顺序值
            """
            self.is_valid(raise_exception=True)
            try:
                new_position = int(new_position)
            except (TypeError, ValueError):
                raise serializers.ValidationError(_("new_position must be an integer"))
            _lock_paragraph_documents(self.data["document_id"])
            # 获取当前段落
            paragraph = Paragraph.objects.get(
                id=self.data.get("paragraph_id"),
                knowledge_id=self.data.get("knowledge_id"),
                document_id=self.data.get("document_id"),
            )
            old_position = paragraph.position

            if old_position < new_position:
                # 如果新顺序在当前顺序之后，更新受影响段落的顺序
                Paragraph.objects.filter(
                    position__gt=old_position, position__lte=new_position, document_id=paragraph.document_id
                ).update(position=F("position") - 1)
            elif old_position > new_position:
                # 如果新顺序在当前顺序之前，更新受影响段落的顺序
                Paragraph.objects.filter(
                    position__lt=old_position, position__gte=new_position, document_id=paragraph.document_id
                ).update(position=F("position") + 1)

            # 更新当前段落的顺序
            paragraph.position = new_position
            if paragraph.origin == ContentOrigin.MANUAL:
                previous = (
                    Paragraph.objects.filter(
                        document_id=paragraph.document_id,
                        origin=ContentOrigin.SYNCED,
                        is_active=True,
                        position__lt=new_position,
                    )
                    .order_by("-position")
                    .first()
                )
                following = (
                    Paragraph.objects.filter(
                        document_id=paragraph.document_id,
                        origin=ContentOrigin.SYNCED,
                        is_active=True,
                        position__gt=new_position,
                    )
                    .order_by("position")
                    .first()
                )
                paragraph.anchor_paragraph = previous or following
                paragraph.placement = "after" if previous else "before"
            paragraph.save()


def delete_problems_and_mappings(paragraph_ids):
    problem_paragraph_mappings = ProblemParagraphMapping.objects.filter(paragraph_id__in=paragraph_ids)
    problem_ids = set(problem_paragraph_mappings.values_list("problem_id", flat=True))

    if problem_ids:
        problem_paragraph_mappings.delete()
        remaining_problem_counts = (
            ProblemParagraphMapping.objects.filter(problem_id__in=problem_ids)
            .values("problem_id")
            .annotate(count=Count("problem_id"))
        )
        remaining_problem_ids = {pc["problem_id"] for pc in remaining_problem_counts}
        problem_ids_to_delete = problem_ids - remaining_problem_ids
        Problem.objects.filter(id__in=problem_ids_to_delete).delete()
    else:
        problem_paragraph_mappings.delete()
