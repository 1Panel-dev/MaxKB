# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： application_chat.py
@date：2025/6/10 11:06
@desc:
"""

import datetime
import os
import re
from tempfile import TemporaryFile
from typing import Dict

import openpyxl
import pytz
from django.core import validators
from django.db import models
from django.db.models import QuerySet, Q
from django.http import StreamingHttpResponse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _, gettext
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from rest_framework import serializers

from application.models import Chat, Application, ChatRecord, ChatSourceChoices
from common.db.search import get_dynamics_model, native_search, native_page_search, native_stream_search
from common.exception.app_exception import AppApiException
from common.utils.common import get_file_content
from maxkb.conf import PROJECT_DIR
from maxkb.settings import TIME_ZONE, edition

EXPORT_CHUNK_SIZE = 1024 * 1024


class ApplicationChatResponseSerializers(serializers.Serializer):
    id = serializers.UUIDField(required=True, label=_("chat id"))
    abstract = serializers.CharField(required=True, label=_("summary"))
    chat_user_id = serializers.UUIDField(required=True, label=_("Chat User ID"))
    chat_user_type = serializers.CharField(required=True, label=_("Chat User Type"))
    is_deleted = serializers.BooleanField(required=True, label=_("Is delete"))
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))
    chat_record_count = serializers.IntegerField(required=True, label=_("Number of conversations"))
    star_num = serializers.IntegerField(required=True, label=_("Number of Likes"))
    trample_num = serializers.IntegerField(required=True, label=_("Number of thumbs-downs"))
    mark_sum = serializers.IntegerField(required=True, label=_("Number of tags"))


class ApplicationChatRecordExportRequest(serializers.Serializer):
    select_ids = serializers.ListField(
        required=True, label=_("Chat ID List"), child=serializers.UUIDField(required=True, label=_("Chat ID"))
    )


class ApplicationChatQuerySerializers(serializers.Serializer):
    workspace_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Workspace ID"))
    abstract = serializers.CharField(required=False, allow_blank=True, allow_null=True, label=_("summary"))
    username = serializers.CharField(required=False, allow_blank=True, allow_null=True, label=_("username"))
    start_time = serializers.DateField(format="%Y-%m-%d", label=_("Start time"))
    end_time = serializers.DateField(format="%Y-%m-%d", label=_("End time"))
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))
    source = serializers.CharField(required=False, allow_blank=True, allow_null=True, label=_("Source"))
    min_star = serializers.IntegerField(required=False, min_value=0, label=_("Minimum number of likes"))
    min_trample = serializers.IntegerField(required=False, min_value=0, label=_("Minimum number of clicks"))
    comparer = serializers.CharField(
        required=False,
        label=_("Comparator"),
        validators=[
            validators.RegexValidator(regex=re.compile("^and|or$"), message=_("Only supports and|or"), code=500)
        ],
    )
    order_by = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("order by"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        query_set = QuerySet(Application).filter(id=self.data.get("application_id"))
        if workspace_id:
            query_set = query_set.filter(workspace_id=workspace_id)
        if not query_set.exists():
            raise AppApiException(500, _("Application id does not exist"))

    def get_end_time(self):
        d = datetime.datetime.strptime(self.data.get("end_time"), "%Y-%m-%d").date()
        naive = datetime.datetime.combine(d, datetime.time.max)
        return timezone.make_aware(naive, timezone.get_default_timezone())

    def get_start_time(self):
        d = datetime.datetime.strptime(self.data.get("start_time"), "%Y-%m-%d").date()
        naive = datetime.datetime.combine(d, datetime.time.min)
        return timezone.make_aware(naive, timezone.get_default_timezone())

    def get_query_set(self, select_ids=None):
        end_time = self.get_end_time()
        start_time = self.get_start_time()
        query_set = QuerySet(
            model=get_dynamics_model(
                {
                    "application_chat.application_id": models.CharField(),
                    "application_chat.abstract": models.CharField(),
                    "application_chat.asker": models.JSONField(),
                    "application_chat.source": models.JSONField(),
                    "star_num": models.IntegerField(),
                    "trample_num": models.IntegerField(),
                    "comparer": models.CharField(),
                    "application_chat.chat_record_count": models.IntegerField(),
                    "application_chat.update_time": models.DateTimeField(),
                    "application_chat.id": models.UUIDField(),
                    "application_chat_record_temp.id": models.UUIDField(),
                }
            )
        )

        base_query_dict = {
            "application_chat.application_id": self.data.get("application_id"),
            "application_chat.update_time__gte": start_time,
            "application_chat.update_time__lte": end_time,
        }
        if "abstract" in self.data and self.data.get("abstract") is not None:
            base_query_dict["application_chat.abstract__icontains"] = self.data.get("abstract")
        if "source" in self.data and self.data.get("source") is not None:
            base_query_dict["application_chat.source__type"] = self.data.get("source")
        if select_ids is not None and len(select_ids) > 0:
            base_query_dict["application_chat.id__in"] = select_ids
        base_condition = Q(**base_query_dict)
        if "username" in self.data and self.data.get("username") is not None:
            username = self.data.get("username")
            base_condition = base_condition & (
                Q(**{"application_chat.asker__username__icontains": username})
                | Q(**{"application_chat.asker__nick_name__icontains": username})
            )
        min_star_query = None
        min_trample_query = None
        if "min_star" in self.data and self.data.get("min_star") is not None:
            min_star_query = Q(star_num__gte=self.data.get("min_star"))
        if "min_trample" in self.data and self.data.get("min_trample") is not None:
            min_trample_query = Q(trample_num__gte=self.data.get("min_trample"))
        if min_star_query is not None and min_trample_query is not None:
            if self.data.get("comparer") is not None and self.data.get("comparer") == "or":
                condition = base_condition & (min_star_query | min_trample_query)
            else:
                condition = base_condition & (min_star_query & min_trample_query)
        elif min_star_query is not None:
            condition = base_condition & min_star_query
        elif min_trample_query is not None:
            condition = base_condition & min_trample_query
        else:
            condition = base_condition

        order_by = self.data.get("order_by")
        if order_by:
            field = order_by.lstrip("-")
            order_by = f"{'-' if order_by.startswith('-') else ''}application_chat.{field}"
        else:
            order_by = "-application_chat.update_time"
        return {"default_queryset": query_set.filter(condition).order_by(order_by)}

    def list(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        return native_search(
            self.get_query_set(),
            select_string=get_file_content(
                os.path.join(
                    PROJECT_DIR,
                    "apps",
                    "application",
                    "sql",
                    (
                        "list_application_chat_ee.sql"
                        if ["PE", "EE"].__contains__(edition)
                        else "list_application_chat.sql"
                    ),
                )
            ),
            with_table_name=False,
        )

    @staticmethod
    def paragraph_list_to_string(paragraph_list):
        return "\n**********\n".join(
            [f"{paragraph.get('title')}:\n{paragraph.get('content')}" for paragraph in paragraph_list]
            if paragraph_list is not None
            else ""
        )

    @staticmethod
    def _messages_text(messages):
        """从 messages 提取用户可见的回答：思考在前，其后按顺序拼接文本、HTML、文件名与错误信息；工具、图表等不导出。"""
        thinking_parts, answer_parts = [], []
        for message in messages or []:
            if not isinstance(message, dict):
                continue
            message_type = message.get("type")
            if message_type == "FILE":
                content = "\n".join(file.get("name") or "" for file in message.get("file_list") or [])
            else:
                content = message.get("content")
            if not isinstance(content, str) or not content:
                continue
            if message_type == "REASONING":
                thinking_parts.append(content)
            elif message_type in ("TEXT", "HTML", "FILE", "FAILURE"):
                answer_parts.append(content)
        return "\n\n".join(thinking_parts + answer_parts)

    @staticmethod
    def to_row(row: Dict):
        # details 单条可达上百 MB，导出不查询；升级前的历史记录没有 question/messages，回退到 problem_text/answer_text
        question = row.get("question")
        question_content = question.get("content") if isinstance(question, dict) else None
        problem_text = (question_content if isinstance(question_content, str) else None) or row.get("problem_text")
        answer_text = ApplicationChatQuerySerializers._messages_text(row.get("messages")) or row.get("answer_text")
        # NULL 表示尚未提取分段的历史记录，留空以区别于没有引用分段的 0
        paragraph_list = row.get("paragraph_list")
        reference_paragraph_len = "" if paragraph_list is None else str(len(paragraph_list))
        reference_paragraph = ApplicationChatQuerySerializers.paragraph_list_to_string(paragraph_list)
        improve_paragraph_list = row.get("improve_paragraph_list") or []
        vote_status_map = {"-1": "未投票", "0": "赞同", "1": "反对"}
        vote_reason_map = {
            "accurate": gettext("accurate"),
            "complete": gettext("complete"),
            "inaccurate": gettext("inaccurate"),
            "incomplete": gettext("incomplete"),
            "other": gettext("Other"),
        }
        return [
            str(row.get("chat_id")),
            row.get("abstract"),
            problem_text,
            answer_text,
            vote_status_map.get(row.get("vote_status")),
            vote_reason_map.get(row.get("vote_reason")),
            row.get("vote_other_content"),
            reference_paragraph_len,
            reference_paragraph,
            "\n".join(
                [
                    f"{improve_paragraph_list[index].get('title')}\n{improve_paragraph_list[index].get('content')}"
                    for index in range(len(improve_paragraph_list))
                ]
            ),
            row.get("asker").get("username"),
            (row.get("message_tokens") or 0) + (row.get("answer_tokens") or 0),
            row.get("ip_address") or "-",
            get_source_display(row.get("source")),
            row.get("run_time"),
            str(
                row.get("create_time").astimezone(pytz.timezone(TIME_ZONE)).strftime("%Y-%m-%d %H:%M:%S")
                if row.get("create_time") is not None
                else None
            ),
        ]

    @staticmethod
    def reset_value(value):
        if isinstance(value, str):
            value = re.sub(ILLEGAL_CHARACTERS_RE, "", value)
            if value.startswith(("=", "+", "-", "@")):
                value = "'" + value
        if isinstance(value, datetime.datetime):
            eastern = pytz.timezone(TIME_ZONE)
            c = datetime.timezone(eastern._utcoffset)
            value = value.astimezone(c)
        return value

    def export(self, data, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        ApplicationChatRecordExportRequest(data=data).is_valid(raise_exception=True)

        def stream_response():
            workbook = openpyxl.Workbook(write_only=True)
            worksheet = workbook.create_sheet(title="Sheet1")
            try:
                page_size = 500
                headers = [
                    gettext("Conversation ID"),
                    gettext("summary"),
                    gettext("User Questions"),
                    gettext("answer"),
                    gettext("User feedback"),
                    gettext("Feedback reason"),
                    gettext("Other reason content"),
                    gettext("Reference segment number"),
                    gettext("Section title + content"),
                    gettext("Annotation"),
                    gettext("User"),
                    gettext("Consuming tokens"),
                    gettext("Ip Address"),
                    gettext("source"),
                    gettext("Time consumed (s)"),
                    gettext("Question Time"),
                ]
                worksheet.append(headers)
                for data_list in native_stream_search(
                    self.get_query_set(data.get("select_ids")),
                    select_string=get_file_content(
                        os.path.join(
                            PROJECT_DIR,
                            "apps",
                            "application",
                            "sql",
                            (
                                "export_application_chat_ee.sql"
                                if ["PE", "EE"].__contains__(edition)
                                else "export_application_chat.sql"
                            ),
                        )
                    ),
                    with_table_name=False,
                    chunk_size=page_size,
                ):
                    for item in data_list:
                        row = [self.reset_value(v) for v in self.to_row(item)]
                        worksheet.append(row)

                with TemporaryFile() as output:
                    workbook.save(output)
                    output.seek(0)
                    while chunk := output.read(EXPORT_CHUNK_SIZE):
                        yield chunk
            finally:
                workbook.close()

        response = StreamingHttpResponse(
            stream_response(), content_type="application/vnd.open.xmlformats-officedocument.spreadsheetml.sheet"
        )
        response["Content-Disposition"] = 'attachment; filename="data.xlsx"'
        return response

    def page(self, current_page: int, page_size: int, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        return native_page_search(
            current_page,
            page_size,
            self.get_query_set(),
            select_string=get_file_content(
                os.path.join(
                    PROJECT_DIR,
                    "apps",
                    "application",
                    "sql",
                    (
                        "list_application_chat_ee.sql"
                        if ["PE", "EE"].__contains__(edition)
                        else "list_application_chat.sql"
                    ),
                )
            ),
            with_table_name=False,
        )


class ChatCountSerializer(serializers.Serializer):
    chat_id = serializers.UUIDField(required=True, label=_("Conversation ID"))

    def get_query_set(self):
        return QuerySet(ChatRecord).filter(chat_id=self.data.get("chat_id"))

    def update_chat(self):
        self.is_valid(raise_exception=True)
        count_chat_record = native_search(
            self.get_query_set(),
            get_file_content(os.path.join(PROJECT_DIR, "apps", "application", "sql", "count_chat_record.sql")),
            with_search_one=True,
        )
        QuerySet(Chat).filter(id=self.data.get("chat_id")).update(
            star_num=count_chat_record.get("star_num", 0) or 0,
            trample_num=count_chat_record.get("trample_num", 0) or 0,
            chat_record_count=count_chat_record.get("chat_record_count", 0) or 0,
            mark_sum=count_chat_record.get("mark_sum", 0) or 0,
        )
        return True


def get_source_display(source):
    if not source or not isinstance(source, dict) or "type" not in source:
        return "-"
    source_type = source.get("type")

    # 定义映射关系
    source_mapping = {
        ChatSourceChoices.ONLINE.value: gettext("Online Usage"),
        ChatSourceChoices.API_CALL.value: gettext("API Call"),
        ChatSourceChoices.ENTERPRISE_WECHAT.value: gettext("Enterprise WeChat"),
        ChatSourceChoices.WECHAT_PUBLIC_ACCOUNT.value: gettext("WeChat Public Account"),
        ChatSourceChoices.LARK.value: gettext("Lark"),
        ChatSourceChoices.DINGTALK.value: gettext("DingTalk"),
        ChatSourceChoices.ENTERPRISE_WECHAT_ROBOT.value: gettext("Enterprise WeChat Robot"),
        ChatSourceChoices.TRIGGER.value: gettext("Trigger"),
        ChatSourceChoices.SLACK.value: gettext("Slack"),
    }

    return source_mapping.get(source_type, str(source_type))
