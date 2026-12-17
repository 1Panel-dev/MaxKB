# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： application_chat_record.py
@date：2025/6/10 15:10
@desc:
"""

from typing import Dict

import uuid_utils.compat as uuid
from django.db import transaction
from django.db.models import QuerySet
from django.db.models.aggregates import Max
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.utils.formatting import lazy_format

from application.models import Application, ApplicationAccessToken, ChatRecord, Chat
from application.serializers.application_chat import ChatCountSerializer
from application.serializers.common import ChatInfo
from common.auth.authentication import get_is_permissions
from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from common.chunk import text_to_chunk
from common.db.search import page_search
from common.exception.app_exception import AppApiException, AppUnauthorizedFailed
from common.utils.common import post
from knowledge.models import Document, Knowledge, Paragraph, Problem, ProblemParagraphMapping
from knowledge.serializers.common import get_embedding_model_id_by_knowledge_id, update_document_char_length
from knowledge.serializers.paragraph import ParagraphSerializers
from knowledge.services.multimodal_retrieval import enrich_paragraph_sources
from knowledge.task.embedding import embedding_by_paragraph, embedding_by_paragraph_list


def _iter_legacy_nodes(nodes):
    """历史格式节点遍历：旧工作流为以节点 id 为 key 的 dict；旧循环节点迭代数据在 loop_node_data，新的在 children。"""
    for node in nodes.values() if isinstance(nodes, dict) else nodes or []:
        if not isinstance(node, dict):
            continue
        yield node
        if node.get("type") != "loop-node":
            continue
        for loop_item in node.get("loop_node_data") or []:
            if isinstance(loop_item, dict):
                yield from _iter_legacy_nodes(loop_item)
        for iteration in node.get("children") or []:
            if isinstance(iteration, list):
                yield from _iter_legacy_nodes(iteration)


def _extract_legacy_paragraph_list(details):
    """
    paragraph_list 为 NULL 的升级前历史记录回退提取，兼容 v1/v2 格式（含简单应用的 search_step）与 v3 格式。
    v3 写入用 ChatRecord.extract_paragraph_list；历史数据补齐后可删除本函数及回退逻辑。
    """
    if not details:
        return []
    search_step = details.get("search_step") if isinstance(details, dict) else None
    paragraph_list = (search_step.get("paragraph_list") if isinstance(search_step, dict) else None) or []
    return ChatRecord.collect_paragraph_list(_iter_legacy_nodes(details), paragraph_list)


class ChatRecordSerializerModel(serializers.ModelSerializer):
    class Meta:
        model = ChatRecord
        fields = [
            "id",
            "chat_id",
            "vote_status",
            "vote_reason",
            "vote_other_content",
            "problem_text",
            "answer_text",
            "message_tokens",
            "answer_tokens",
            "const",
            "improve_paragraph_id_list",
            "run_time",
            "index",
            "answer_text_list",
            "create_time",
            "update_time",
            "version",
            "question",
            "messages",
        ]


class ChatRecordOperateSerializer(serializers.Serializer):
    chat_id = serializers.UUIDField(required=True, label=_("Conversation ID"))
    workspace_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Workspace ID"))
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))
    chat_record_id = serializers.UUIDField(required=True, label=_("Conversation record id"))
    chat_user_id = serializers.UUIDField(required=False, allow_null=True, label=_("Chat User ID"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        chat_user_id = self.data.get("chat_user_id")
        query_set = QuerySet(Chat).filter(id=self.data.get("chat_id"), application_id=self.data.get("application_id"))
        if workspace_id:
            query_set = query_set.filter(application__workspace_id=workspace_id)
        if chat_user_id:
            query_set = query_set.filter(chat_user_id=chat_user_id)
        if not query_set.exists():
            raise AppApiException(500, gettext("Conversation does not exist"))

    def get_chat_record(self):
        chat_record_id = self.data.get("chat_record_id")
        chat_id = self.data.get("chat_id")
        chat_info: ChatInfo = ChatInfo.get_cache(chat_id)
        if chat_info is not None:
            chat_record_list = [
                chat_record for chat_record in chat_info.chat_record_list if str(chat_record.id) == str(chat_record_id)
            ]
            if chat_record_list is not None and len(chat_record_list):
                return chat_record_list[-1]
        return (
            QuerySet(ChatRecord)
            .filter(id=chat_record_id, chat_id=chat_id, chat__application_id=self.data.get("application_id"))
            .first()
        )

    def one(self, debug):
        self.is_valid(raise_exception=True)
        application_access_token = (
            QuerySet(ApplicationAccessToken).filter(application_id=self.data.get("application_id")).first()
        )
        if application_access_token is None:
            raise AppApiException(500, gettext("Application authentication information does not exist"))
        chat_record = self.get_chat_record()
        if chat_record is None:
            raise AppApiException(500, gettext("Conversation does not exist"))
        if chat_record.paragraph_list is None:
            # 升级前的历史记录：详情已加载 details，直接提取，历史数据补齐后可删除
            chat_record.paragraph_list = _extract_legacy_paragraph_list(chat_record.details)
        return ApplicationChatRecordQuerySerializers.reset_chat_record(
            chat_record,
            True if debug else application_access_token.show_source,
            True if debug else application_access_token.show_exec,
        )


class ApplicationChatRecordQuerySerializers(serializers.Serializer):
    workspace_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Workspace ID"))
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))
    chat_id = serializers.UUIDField(required=True, label=_("Chat ID"))
    order_asc = serializers.BooleanField(required=False, allow_null=True, label=_("Is it in order"))
    order_by = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("order by"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        query_set = QuerySet(Application).filter(id=self.data.get("application_id"))
        if workspace_id:
            query_set = query_set.filter(workspace_id=workspace_id)
        if not query_set.exists():
            raise AppApiException(500, _("Application id does not exist"))
        if not Chat.objects.filter(
            id=self.data.get("chat_id"), application_id=self.data.get("application_id")
        ).exists():
            raise AppApiException(500, _("Chat records for the application do not exist"))

    def list(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        order_by = self.data.get("order_by") or (
            "create_time" if self.data.get("order_asc") is None or self.data.get("order_asc") else "-create_time"
        )
        return [
            ChatRecordSerializerModel(chat_record).data
            for chat_record in QuerySet(ChatRecord)
            .filter(chat_id=self.data.get("chat_id"), chat__application_id=self.data.get("application_id"))
            # 只查序列化用到的字段，不读取 details、workflow_context（单条可达上百 MB）
            .only(*ChatRecordSerializerModel.Meta.fields)
            .order_by(order_by)
        ]

    @staticmethod
    def get_paragraph_list(chat_record):
        """知识来源分段，读 paragraph_list 列；升级前历史记录的 NULL 由调用方先补齐。"""
        return list(chat_record.paragraph_list or [])

    @staticmethod
    def get_source_dict(chat_record):
        """知识来源：引用分段（补充文档元数据）及其所属知识库。"""
        paragraph_list = enrich_paragraph_sources(ApplicationChatRecordQuerySerializers.get_paragraph_list(chat_record))
        knowledge_dict = {
            paragraph.get("knowledge_id"): {
                "knowledge_name": paragraph.get("knowledge_name"),
                "knowledge_type": paragraph.get("knowledge_type"),
            }
            for paragraph in paragraph_list
        }
        return {
            "knowledge_list": [{"id": knowledge_id, **knowledge} for knowledge_id, knowledge in knowledge_dict.items()],
            "paragraph_list": paragraph_list,
        }

    @staticmethod
    def clean_improve_paragraph_id_list(chat_record):
        """移除已被删除的标注分段 id。"""
        if not chat_record.improve_paragraph_id_list:
            return
        paragraph_id_list = [
            str(paragraph_id)
            for paragraph_id in QuerySet(Paragraph)
            .filter(id__in=chat_record.improve_paragraph_id_list)
            .values_list("id", flat=True)
        ]
        if len(paragraph_id_list) < len(chat_record.improve_paragraph_id_list):
            chat_record.improve_paragraph_id_list = [
                paragraph_id
                for paragraph_id in chat_record.improve_paragraph_id_list
                if paragraph_id in paragraph_id_list
            ]
            chat_record.save()

    @staticmethod
    def to_page_record(chat_record, show_source):
        """分页记录：show_source 为是时返回知识来源；不含执行详情，不读取 details。"""
        ApplicationChatRecordQuerySerializers.clean_improve_paragraph_id_list(chat_record)
        return {
            **ChatRecordSerializerModel(chat_record).data,
            **(ApplicationChatRecordQuerySerializers.get_source_dict(chat_record) if show_source else {}),
        }

    @staticmethod
    def reset_chat_record(chat_record, show_source, show_exec):
        """单条记录详情：在分页记录基础上返回执行详情，show_exec 为否时只返回开始节点。"""
        details = chat_record.details
        node_list = details.values() if isinstance(details, dict) else details
        padding_problem = details.get("problem_padding") if isinstance(details, dict) else None
        return {
            **ApplicationChatRecordQuerySerializers.to_page_record(chat_record, show_source),
            "padding_problem_text": (padding_problem or {}).get("padding_problem_text"),
            "execution_details": [node for node in node_list if show_exec or node.get("type") == "start-node"],
        }

    def page(self, current_page: int, page_size: int, with_valid=True, show_source=None):
        if with_valid:
            self.is_valid(raise_exception=True)
        order_by = self.data.get("order_by") or (
            "-create_time" if self.data.get("order_asc") is None or self.data.get("order_asc") else "create_time"
        )
        show_source = True if show_source is None else show_source
        query_set = (
            QuerySet(ChatRecord)
            .filter(chat_id=self.data.get("chat_id"), chat__application_id=self.data.get("application_id"))
            .order_by(order_by)
            .defer("details", "workflow_context")
        )
        page = page_search(current_page, page_size, query_set, post_records_handler=lambda chat_record: chat_record)
        self.fill_paragraph_list(page["records"])
        page["records"] = [self.to_page_record(chat_record, show_source) for chat_record in page["records"]]
        return page

    @staticmethod
    def fill_paragraph_list(chat_record_list):
        pending_dict = {
            chat_record.id: chat_record for chat_record in chat_record_list if chat_record.paragraph_list is None
        }
        if not pending_dict:
            return
        details_query = QuerySet(ChatRecord).filter(id__in=pending_dict.keys()).values_list("id", "details")
        for chat_record_id, details in details_query.iterator(chunk_size=1):
            pending_dict[chat_record_id].paragraph_list = _extract_legacy_paragraph_list(details)
        ChatRecord.objects.bulk_update(pending_dict.values(), ["paragraph_list"])


class ParagraphModel(serializers.ModelSerializer):
    class Meta:
        model = Paragraph
        fields = "__all__"


def get_improve_chat_record(data):
    query_set = QuerySet(ChatRecord).filter(
        id=data.get("chat_record_id"),
        chat_id=data.get("chat_id"),
        chat__application_id=data.get("application_id"),
    )
    if data.get("workspace_id"):
        query_set = query_set.filter(chat__application__workspace_id=data["workspace_id"])
    chat_record = query_set.first()
    if chat_record is None:
        raise AppApiException(500, gettext("Conversation record does not exist"))
    return chat_record


class ChatRecordImproveSerializer(serializers.Serializer):
    workspace_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Workspace ID"))

    application_id = serializers.UUIDField(required=True, label=_("Application ID"))

    chat_id = serializers.UUIDField(required=True, label=_("Conversation ID"))

    chat_record_id = serializers.UUIDField(required=True, label=_("Conversation record id"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        query_set = QuerySet(Application).filter(id=self.data.get("application_id"))
        if workspace_id:
            query_set = query_set.filter(workspace_id=workspace_id)
        if not query_set.exists():
            raise AppApiException(500, _("Application id does not exist"))

    def get(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        chat_record = get_improve_chat_record(self.data)
        if chat_record.improve_paragraph_id_list is None or len(chat_record.improve_paragraph_id_list) == 0:
            return []

        paragraph_model_list = QuerySet(Paragraph).filter(id__in=chat_record.improve_paragraph_id_list)
        if len(paragraph_model_list) < len(chat_record.improve_paragraph_id_list):
            paragraph_model_id_list = [str(p.id) for p in paragraph_model_list]
            chat_record.improve_paragraph_id_list = list(
                filter(lambda p_id: paragraph_model_id_list.__contains__(p_id), chat_record.improve_paragraph_id_list)
            )
            chat_record.save()
        return [ParagraphModel(p).data for p in paragraph_model_list]


class ApplicationChatRecordImproveInstanceSerializer(serializers.Serializer):
    title = serializers.CharField(
        required=False, max_length=256, allow_null=True, allow_blank=True, label=_("Section title")
    )
    content = serializers.CharField(required=True, label=_("Paragraph content"))

    problem_text = serializers.CharField(
        required=False, max_length=256, allow_null=True, allow_blank=True, label=_("question")
    )


class ApplicationChatRecordAddKnowledgeSerializer(serializers.Serializer):
    workspace_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Workspace ID"))
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))
    knowledge_id = serializers.UUIDField(required=True, label=_("Knowledge base id"))
    document_id = serializers.UUIDField(required=True, label=_("Document id"))
    chat_ids = serializers.ListSerializer(child=serializers.UUIDField(), required=True, label=_("Conversation ID"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        query_set = QuerySet(Application).filter(id=self.data.get("application_id"))
        if workspace_id:
            query_set = query_set.filter(workspace_id=workspace_id)
        if not query_set.exists():
            raise AppApiException(500, _("Application id does not exist"))
        if not Document.objects.filter(id=self.data["document_id"], knowledge_id=self.data["knowledge_id"]).exists():
            raise AppApiException(500, gettext("The document id is incorrect"))
        authorized_ids = self.get_records().values_list("chat_id", flat=True).distinct()
        if set(map(str, self.data["chat_ids"])) != set(map(str, authorized_ids)):
            raise AppApiException(500, gettext("The chat id is incorrect"))

    def get_records(self):
        return ChatRecord.objects.filter(
            chat_id__in=self.data["chat_ids"], chat__application_id=self.data["application_id"]
        )

    @staticmethod
    def post_embedding_paragraph(paragraph_ids, knowledge_id):
        model_id = get_embedding_model_id_by_knowledge_id(knowledge_id)
        embedding_by_paragraph_list(paragraph_ids, model_id)

    @post(post_function=post_embedding_paragraph)
    @transaction.atomic
    def post_improve(self, instance: Dict, request=None, scope="WORKSPACE", with_valid=True):
        if with_valid:
            ApplicationChatRecordAddKnowledgeSerializer(data=instance).is_valid(raise_exception=True)
        self.is_valid(raise_exception=True)
        if scope == "WORKSPACE":
            is_permission = get_is_permissions(
                request=request, workspace_id=self.data.get("workspace_id"), knowledge_id=self.data.get("knowledge_id")
            )(
                PermissionConstants.KNOWLEDGE_DOCUMENT_EDIT.get_workspace_knowledge_permission(),
                PermissionConstants.KNOWLEDGE_DOCUMENT_EDIT.get_workspace_permission_workspace_manage_role(),
                RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
            )
        else:
            is_permission = get_is_permissions(
                request=request, workspace_id=self.data.get("workspace_id"), knowledge_id=self.data.get("knowledge_id")
            )(PermissionConstants.RESOURCE_KNOWLEDGE_DOCUMENT_EDIT, RoleConstants.ADMIN)
        if not is_permission:
            raise AppUnauthorizedFailed(403, gettext("No permission to access"))

        chat_ids = instance["chat_ids"]
        document_id = instance["document_id"]
        knowledge_id = instance["knowledge_id"]

        # 获取所有聊天记录
        chat_record_list = list(self.get_records())
        if {str(record.chat_id) for record in chat_record_list} != set(map(str, chat_ids)):
            raise AppApiException(500, gettext("Conversation records that do not exist"))

        # 批量创建段落和问题映射
        paragraphs = []
        paragraph_ids = []
        problem_paragraph_mappings = []
        for chat_record in chat_record_list:
            answer_text = "".join([r.get("content") for r in chat_record.messages if r.get("type") == "TEXT"])
            problem_text = chat_record.question.get("content")
            paragraph = Paragraph(
                id=uuid.uuid7(),
                document_id=document_id,
                content=answer_text,
                knowledge_id=knowledge_id,
                title=problem_text,
                chunks=text_to_chunk(answer_text),
            )
            problem, _ = Problem.objects.get_or_create(content=problem_text, knowledge_id=knowledge_id)
            problem_paragraph_mapping = ProblemParagraphMapping(
                id=uuid.uuid7(),
                knowledge_id=knowledge_id,
                document_id=document_id,
                problem_id=problem.id,
                paragraph_id=paragraph.id,
            )
            paragraphs.append(paragraph)
            paragraph_ids.append(paragraph.id)
            problem_paragraph_mappings.append(problem_paragraph_mapping)
            chat_record.improve_paragraph_id_list.append(paragraph.id)

        # 处理段落位置
        self.prepend_paragraphs(document_id, paragraphs)

        # 批量创建新段落和问题映射
        Paragraph.objects.bulk_create(paragraphs)
        ProblemParagraphMapping.objects.bulk_create(problem_paragraph_mappings)

        # 批量保存聊天记录
        ChatRecord.objects.bulk_update(chat_record_list, ["improve_paragraph_id_list"])
        update_document_char_length(document_id)
        for chat_id in chat_ids:
            ChatCountSerializer(data={"chat_id": chat_id}).update_chat()

        return paragraph_ids, knowledge_id

    @staticmethod
    def prepend_paragraphs(document_id, paragraphs):
        # 获取所有现有段落
        existing_paragraphs = list(Paragraph.objects.filter(document_id=document_id).order_by("position"))

        # 计算新段落数量
        new_count = len(paragraphs)

        # 如果已有段落，需要重新调整所有段落的位置
        if existing_paragraphs:
            # 为现有段落重新分配位置，从新段落数量+1开始
            for i, existing_paragraph in enumerate(existing_paragraphs):
                existing_paragraph.position = new_count + i + 1

            # 批量更新现有段落位置
            if existing_paragraphs:
                Paragraph.objects.bulk_update(existing_paragraphs, ["position"])

        # 为新段落分配位置，从1开始
        for i, paragraph in enumerate(paragraphs):
            paragraph.position = i + 1


class ApplicationChatRecordImproveSerializer(serializers.Serializer):
    chat_id = serializers.UUIDField(required=True, label=_("Conversation ID"))

    chat_record_id = serializers.UUIDField(required=True, label=_("Conversation record id"))

    knowledge_id = serializers.UUIDField(required=True, label=_("Knowledge base id"))

    document_id = serializers.UUIDField(required=True, label=_("Document id"))
    application_id = serializers.UUIDField(required=True, label=_("Application id"))

    workspace_id = serializers.CharField(required=True, label=_("Workspace ID"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        query_set = QuerySet(Application).filter(id=self.data.get("application_id"))
        if workspace_id:
            query_set = query_set.filter(workspace_id=workspace_id)
        if not query_set.exists():
            raise AppApiException(500, _("Application id does not exist"))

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
            raise AppApiException(500, gettext("The document id is incorrect"))

    @staticmethod
    def post_embedding_paragraph(chat_record, paragraph_id, knowledge_id):
        model_id = get_embedding_model_id_by_knowledge_id(knowledge_id)
        # 发送向量化事件
        embedding_by_paragraph(paragraph_id, model_id)
        return chat_record

    @post(post_function=post_embedding_paragraph)
    @transaction.atomic
    def improve(self, instance: Dict, request=None, scope="WORKSPACE", with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        if scope == "WORKSPACE":
            is_permission = get_is_permissions(
                request, workspace_id=self.data.get("workspace_id"), knowledge_id=self.data.get("knowledge_id")
            )(
                PermissionConstants.KNOWLEDGE_DOCUMENT_EDIT.get_workspace_knowledge_permission(),
                PermissionConstants.KNOWLEDGE_DOCUMENT_EDIT.get_workspace_permission_workspace_manage_role(),
                RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
            )
        else:
            is_permission = get_is_permissions(
                request, workspace_id=self.data.get("workspace_id"), knowledge_id=self.data.get("knowledge_id")
            )(PermissionConstants.RESOURCE_KNOWLEDGE_DOCUMENT_EDIT, RoleConstants.ADMIN)
        if not is_permission:
            raise AppUnauthorizedFailed(403, gettext("No permission to access"))
        ApplicationChatRecordImproveInstanceSerializer(data=instance).is_valid(raise_exception=True)
        chat_record = get_improve_chat_record(self.data)

        document_id = self.data.get("document_id")
        knowledge_id = self.data.get("knowledge_id")
        max_position = (
            Paragraph.objects.filter(document_id=document_id).aggregate(max_position=Max("position"))["max_position"]
            or 0
        )
        paragraph = Paragraph(
            id=uuid.uuid7(),
            document_id=document_id,
            content=instance.get("content"),
            knowledge_id=knowledge_id,
            title=instance.get("title") if "title" in instance else "",
            position=max_position + 1,
            chunks=text_to_chunk(instance.get("content", "")),
        )
        problem_text = (
            instance.get("problem_text") if instance.get("problem_text") is not None else chat_record.problem_text
        )
        problem, _ = QuerySet(Problem).get_or_create(content=problem_text, knowledge_id=knowledge_id)
        problem_paragraph_mapping = ProblemParagraphMapping(
            id=uuid.uuid7(),
            knowledge_id=knowledge_id,
            document_id=document_id,
            problem_id=problem.id,
            paragraph_id=paragraph.id,
        )
        # 插入段落
        paragraph.save()
        # 插入关联问题
        problem_paragraph_mapping.save()
        chat_record.improve_paragraph_id_list.append(paragraph.id)
        update_document_char_length(document_id)
        # 添加标注
        chat_record.save()
        ChatCountSerializer(data={"chat_id": chat_record.chat_id}).update_chat()
        return ChatRecordSerializerModel(chat_record).data, paragraph.id, knowledge_id

    class Operate(serializers.Serializer):
        chat_id = serializers.UUIDField(required=True, label=_("Conversation ID"))

        chat_record_id = serializers.UUIDField(required=True, label=_("Conversation record id"))

        knowledge_id = serializers.UUIDField(required=True, label=_("Knowledge base id"))

        document_id = serializers.UUIDField(required=True, label=_("Document id"))

        paragraph_id = serializers.UUIDField(required=True, label=_("Paragraph id"))

        application_id = serializers.UUIDField(required=True, label=_("Application ID"))

        workspace_id = serializers.CharField(required=True, label=_("Workspace ID"))

        def delete(self, request=None, scope="WORKSPACE", with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
                if scope == "WORKSPACE":
                    is_permission = get_is_permissions(
                        request=request,
                        workspace_id=self.data.get("workspace_id"),
                        knowledge_id=self.data.get("knowledge_id"),
                    )(
                        PermissionConstants.KNOWLEDGE_DOCUMENT_EDIT.get_workspace_knowledge_permission(),
                        PermissionConstants.KNOWLEDGE_DOCUMENT_EDIT.get_workspace_permission_workspace_manage_role(),
                        RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
                    )
                else:
                    is_permission = get_is_permissions(
                        request=request,
                        workspace_id=self.data.get("workspace_id"),
                        knowledge_id=self.data.get("knowledge_id"),
                    )(PermissionConstants.RESOURCE_KNOWLEDGE_DOCUMENT_EDIT, RoleConstants.ADMIN)

                if not is_permission:
                    raise AppUnauthorizedFailed(403, gettext("No permission to access"))

            workspace_id = self.data.get("workspace_id")
            knowledge_id = self.data.get("knowledge_id")
            document_id = self.data.get("document_id")
            paragraph_id = self.data.get("paragraph_id")
            chat_record = get_improve_chat_record(self.data)
            if not chat_record.improve_paragraph_id_list.__contains__(uuid.UUID(paragraph_id)):
                message = lazy_format(
                    gettext(
                        "The paragraph id is wrong. The current conversation record does not exist. [{paragraph_id}] paragraph id"
                    ),
                    paragraph_id=paragraph_id,
                )
                raise AppApiException(500, message.__str__())
            chat_record.improve_paragraph_id_list = [
                row for row in chat_record.improve_paragraph_id_list if str(row) != paragraph_id
            ]
            chat_record.save()
            ChatCountSerializer(data={"chat_id": chat_record.chat_id}).update_chat()
            o = ParagraphSerializers.Operate(
                data={
                    "workspace_id": workspace_id,
                    "knowledge_id": knowledge_id,
                    "document_id": document_id,
                    "paragraph_id": paragraph_id,
                }
            )
            o.is_valid(raise_exception=True)
            o.delete()
            return True
