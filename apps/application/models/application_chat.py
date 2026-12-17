# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： application_chat_log.py
@date：2025/5/29 17:12
@desc:
"""

import uuid_utils.compat as uuid
from django.contrib.postgres.fields import ArrayField
from django.db import models

from application.models import Application
from common.encoder.encoder import SystemEncoder
from common.mixins.app_model_mixin import AppModelMixin
from common.utils.messages_util import to_ai_message_list, to_human_message_list
from users.models import User


class ChatUserType(models.TextChoices):
    ANONYMOUS_USER = "ANONYMOUS_USER", "匿名用户"
    CHAT_USER = "CHAT_USER", "对话用户"
    SYSTEM_API_KEY = "SYSTEM_API_KEY", "系统API_KEY"
    APPLICATION_API_KEY = "APPLICATION_API_KEY", "应用API_KEY"
    PLATFORM_USER = "PLATFORM_USER", "平台用户"
    SYSTEM_USER = "SYSTEM_USER", "系统用户"


class ExecuteType(models.TextChoices):
    DEBUG = "DEBUG"
    CHAT = "CHAT"


def default_asker():
    return {"username": "游客"}


class Chat(AppModelMixin):
    id = models.UUIDField(primary_key=True, max_length=128, default=uuid.uuid7, editable=False, verbose_name="主键id")
    application = models.ForeignKey(Application, on_delete=models.CASCADE)
    abstract = models.CharField(max_length=1024, verbose_name="摘要")
    chat_user_id = models.CharField(verbose_name="对话用户id", default=None, null=True)
    chat_user_type = models.CharField(
        max_length=64, verbose_name="客户端类型", choices=ChatUserType.choices, default=ChatUserType.ANONYMOUS_USER
    )
    execute_type = models.CharField(
        max_length=64, verbose_name="执行类型", choices=ChatUserType.choices, default=ExecuteType.CHAT
    )
    is_deleted = models.BooleanField(verbose_name="逻辑删除", default=False)
    asker = models.JSONField(verbose_name="访问者", default=default_asker, encoder=SystemEncoder)
    meta = models.JSONField(verbose_name="元数据", default=dict)
    star_num = models.IntegerField(verbose_name="点赞数量", default=0)
    trample_num = models.IntegerField(verbose_name="点踩数量", default=0)
    chat_record_count = models.IntegerField(verbose_name="对话次数", default=0)
    mark_sum = models.IntegerField(verbose_name="标记数量", default=0)
    source = models.JSONField(verbose_name="来源", default=dict)
    ip_address = models.CharField(max_length=128, verbose_name="ip地址", default="")

    class Meta:
        db_table = "application_chat"


class VoteChoices(models.TextChoices):
    """订单类型"""

    UN_VOTE = "-1", "未投票"
    STAR = "0", "赞同"
    TRAMPLE = "1", "反对"


class VoteReasonChoices(models.TextChoices):
    ACCURATE = "accurate", "内容准确"
    COMPLETE = "complete", "内容完善"
    INACCURATE = "inaccurate", "内容不准确"
    INCOMPLETE = "incomplete", "内容不完善"
    OTHER = "other", "其他"


class ShareLinkType(models.TextChoices):
    PUBLIC = "PUBLIC", "public"
    PRIVATE = "PRIVATE", "private"


class ChatSourceChoices(models.TextChoices):
    ONLINE = "ONLINE", "线上使用"
    API_CALL = "API_CALL", "API调用"
    ENTERPRISE_WECHAT = "ENTERPRISE_WECHAT", "企业微信"
    WECHAT_PUBLIC_ACCOUNT = "WECHAT_PUBLIC_ACCOUNT", "微信公众号"
    LARK = "LARK", "飞书"
    DINGTALK = "DINGTALK", "钉钉"
    ENTERPRISE_WECHAT_ROBOT = "ENTERPRISE_WECHAT_ROBOT", "企业微信机器人"
    TRIGGER = "TRIGGER", "触发器"
    SLACK = "SLACK", "Slack"


def _iter_workflow_nodes(nodes: list):
    """遍历 v3 节点详情列表；循环节点的每次迭代在 children 中为一个节点列表，递归展开，支持循环嵌套。"""
    for node in nodes or []:
        yield node
        if node.get("type") == "loop-node":
            for iteration in node.get("children") or []:
                yield from _iter_workflow_nodes(iteration)


class ChatRecord(AppModelMixin):
    """
    对话日志 详情
    """

    id = models.UUIDField(primary_key=True, max_length=128, default=uuid.uuid7, editable=False, verbose_name="主键id")
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE)
    vote_status = models.CharField(
        verbose_name="投票", max_length=10, choices=VoteChoices.choices, default=VoteChoices.UN_VOTE
    )
    vote_reason = models.CharField(
        verbose_name="投票原因", max_length=50, choices=VoteReasonChoices.choices, null=True, blank=True
    )
    vote_other_content = models.CharField(verbose_name="其他原因", max_length=1024, default="")
    problem_text = models.CharField(max_length=10240, verbose_name="问题")
    answer_text = models.CharField(max_length=40960, verbose_name="答案")
    answer_text_list = ArrayField(verbose_name="改进标注列表", base_field=models.JSONField(), default=list)
    message_tokens = models.IntegerField(verbose_name="请求token数量", default=0)
    answer_tokens = models.IntegerField(verbose_name="响应token数量", default=0)
    const = models.IntegerField(verbose_name="总费用", default=0)
    details = models.JSONField(verbose_name="对话详情", default=dict, encoder=SystemEncoder)
    paragraph_list = models.JSONField(verbose_name="知识来源分段", null=True, default=None, encoder=SystemEncoder)
    improve_paragraph_id_list = ArrayField(
        verbose_name="改进标注列表", base_field=models.UUIDField(max_length=128, blank=True), default=list
    )
    run_time = models.FloatField(verbose_name="运行时长", default=0)
    index = models.IntegerField(verbose_name="对话下标")
    source = models.JSONField(verbose_name="来源", default=dict)
    ip_address = models.CharField(max_length=128, verbose_name="ip地址", default="")
    version = models.IntegerField(verbose_name="版本号", default=1)
    question = models.JSONField(verbose_name="用户的消息", default=dict, encoder=SystemEncoder)
    messages = ArrayField(verbose_name="响应message", base_field=models.JSONField(), default=list)

    workflow_context = models.JSONField(verbose_name="工作流上下文", default=dict, null=True, blank=True)

    def get_human_message(self):
        return to_human_message_list(self.question)

    def get_ai_message(self):
        return to_ai_message_list(self.messages)

    @staticmethod
    def collect_paragraph_list(nodes, paragraph_list=None) -> list:
        """收集开启了「显示知识来源」的检索、重排节点分段，按分段 id 去重。"""
        paragraph_list = list(paragraph_list or [])
        for node in nodes:
            if not node.get("show_knowledge", False):
                continue
            if node.get("type") == "search-knowledge-node":
                paragraph_list.extend(node.get("paragraph_list") or [])
            elif node.get("type") == "reranker-node":
                paragraph_list.extend(
                    result.get("metadata")
                    for result in node.get("result_list") or []
                    if "document_id" in (result.get("metadata") or {})
                    and "knowledge_id" in (result.get("metadata") or {})
                )
        return list({paragraph.get("id"): paragraph for paragraph in paragraph_list}.values())

    @staticmethod
    def extract_paragraph_list(details: list) -> list:
        """写入 details 时提取 paragraph_list 列，details 为 v3 节点详情列表。"""
        return ChatRecord.collect_paragraph_list(_iter_workflow_nodes(details))

    def get_node_details_runtime_node_id(self, runtime_node_id):
        for node_details in self.details:
            if node_details.get("node_id") == runtime_node_id:
                return node_details
        return None

    class Meta:
        db_table = "application_chat_record"


class ApplicationChatUserStats(AppModelMixin):
    id = models.UUIDField(primary_key=True, max_length=128, default=uuid.uuid7, editable=False, verbose_name="主键id")
    chat_user_id = models.UUIDField(max_length=128, default=uuid.uuid7, verbose_name="对话用户id")
    chat_user_type = models.CharField(
        max_length=64, verbose_name="对话用户类型", choices=ChatUserType.choices, default=ChatUserType.ANONYMOUS_USER
    )
    application = models.ForeignKey(Application, on_delete=models.CASCADE, verbose_name="应用id")
    access_num = models.IntegerField(default=0, verbose_name="访问总次数次数")
    intraday_access_num = models.IntegerField(default=0, verbose_name="当日访问次数")

    class Meta:
        db_table = "application_chat_user_stats"
        indexes = [
            models.Index(fields=["application_id", "chat_user_id"]),
        ]


class ChatShareLink(AppModelMixin):
    id = models.UUIDField(primary_key=True, max_length=128, default=uuid.uuid7, editable=False, verbose_name="主键id")
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE)
    application = models.ForeignKey(Application, on_delete=models.CASCADE)
    share_type = models.CharField(max_length=20, choices=ShareLinkType.choices, default=ShareLinkType.PUBLIC)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, db_constraint=False, blank=True, null=True)
    chat_record_ids = ArrayField(base_field=models.UUIDField(max_length=128))

    class Meta:
        db_table = "application_chat_share_link"


class ApplicationLongTermMemory(AppModelMixin):
    id = models.UUIDField(primary_key=True, max_length=128, default=uuid.uuid7, editable=False, verbose_name="主键id")
    application = models.ForeignKey(Application, on_delete=models.CASCADE, db_constraint=False, verbose_name="所属应用")
    chat_user_id = models.CharField(max_length=128, verbose_name="对话用户id", db_index=True)
    memory = models.TextField(verbose_name="长期记忆内容", default="")

    class Meta:
        db_table = "application_long_term_memory"
        unique_together = [("application", "chat_user_id")]
        indexes = [
            models.Index(fields=["application_id", "chat_user_id"]),
        ]
