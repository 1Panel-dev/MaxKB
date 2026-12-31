# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： chat.py
@date：2025/6/9 11:23
@desc: 对话新实现（统一走 workflow 引擎、去除 ChatInfo 与 Redis 会话缓存）。
"""

import json
import queue
import queue as thread_queue
import threading
import time

import uuid_utils
import uuid_utils.compat as uuid
from django.db import connection
from django.db.models import F, QuerySet
from django.db.models.expressions import RawSQL
from django.http import StreamingHttpResponse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers
from rest_framework.request import Request

from common.utils.common import to_stream_response_simple
from application.long_term_memory import enqueue_round_memory
from application.models import (
    Application,
    ApplicationVersion,
    ApplicationAccessToken,
    ApplicationChatUserStats,
    Chat,
    ChatRecord,
    ChatUserType,
    ExecuteType,
)
from application.serializers.application import ApplicationOperateSerializer
from application.serializers.application_chat import ChatCountSerializer
from application.serializers.common import load_debug_workflow_context, resolve_chat_user, resolve_chat_user_group
from chat.serializers.chat_history import ChatHistory
from application.workflow.common import WorkflowType, new_instance
from application.workflow.i_node import Signal
from application.workflow.message.aggregator import AggregationManager
from application.workflow.message.struct.failure_content import FailureContent
from application.workflow.file_access import root_context
from application.workflow.message_queue import DEFAULT_TTL, get_message_queue
from application.workflow import run_owner
from application.workflow.resume_slot import ResumeSlot
from application.workflow.nodes import get_start_node
from application.workflow.nodes.start_node.start_node import get_default_global_variable
from application.workflow.workflow_manage import WorkflowManage, CallBack
from application.workflow.workflow_run_registry import WorkflowRunRegistry
from knowledge.services.retrieval_access import identity_from_server
from chat.template.agent_simple import build_workflow
from common import result
from common.exception.app_exception import AppApiException, AppChatNumOutOfBoundsFailed, ChatException
from common.handle.base_to_response import BaseToResponse
from common.handle.impl.response.openai_to_response import OpenaiToResponse
from common.handle.impl.response.system_to_response import SystemToResponse
from common.utils.logger import maxkb_logger
from common.utils.thread_pool import release_connection_before_wait
from models_provider.models import Status
from system_manage.models.chat_user_token_quota import ChatUserTokenQuota

_CHAT_UNSET = object()
_SSE_HEARTBEAT_SECONDS = 15


def _wait_for_stream_item(source, idle_timeout=None, *, prepare=None):
    """等待业务消息时发送 SSE 注释，心跳不写入消息队列，也不延长续传的空闲期限。"""
    now = time.monotonic()
    deadline = now + idle_timeout if idle_timeout is not None else None
    next_ping = now + _SSE_HEARTBEAT_SECONDS
    while True:
        if deadline is not None and now >= deadline:
            raise queue.Empty
        if now >= next_ping:
            yield ": ping\n\n"
            now = time.monotonic()
            next_ping = now + _SSE_HEARTBEAT_SECONDS
            continue
        wake_at = min(next_ping, deadline) if deadline is not None else next_ping
        try:
            item = source.get(timeout=wake_at - now)
        except queue.Empty:
            pass
        else:
            if prepare is None:
                return item
            # OpenAI 兼容流可能连续过滤进度消息，只有实际输出的帧才能重新计时。
            frame = prepare(item)
            if frame is not None:
                return frame
        now = time.monotonic()


def get_work_flow(application):
    if application.type == "WORK_FLOW":
        return application.work_flow
    return build_workflow(application)


def init_chat_variable(workflow_manage, workflow, chat_variable):
    base_node = workflow.get_node("base-node")
    chat_input_field_list = base_node.properties.get("chat_input_field_list", []) if base_node else []
    workflow_manage.context["chat"] = {**get_default_global_variable(chat_input_field_list), **chat_variable}


class ChatMessageSerializers(serializers.Serializer):
    """新流程的对话入参（去掉旧工作流调试字段 node_id/runtime_node_id/node_data/child_node）。"""

    message = serializers.DictField(required=True, label=_("User Questions"))
    stream = serializers.BooleanField(required=False, default=True, label=_("Is the answer in streaming mode"))
    re_chat = serializers.BooleanField(required=False, default=False, label=_("Do you want to reply again"))
    chat_record_id = serializers.UUIDField(required=False, allow_null=True, label=_("Conversation record id"))
    form_data = serializers.DictField(required=False, label=_("Global variables"))
    # Form 提交时的定位信息 {id, index, children}
    position = serializers.DictField(required=False, allow_null=True, label=_("Form position"))
    chunk_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Chunk id"))


class DebugChatSerializers(serializers.Serializer):
    chat_id = serializers.UUIDField(required=True, label=_("Conversation ID"))
    workspace_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Workspace ID"))
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))
    chat_user_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Client id"))
    chat_user_type = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Client Type"))
    ip_address = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("IP Address"))
    source = serializers.JSONField(required=False, allow_null=True, label=_("Source"))

    def chat(self, instance: dict, base_to_response: BaseToResponse = SystemToResponse()):
        self.is_valid(raise_exception=True)
        return ChatSerializers(
            data={
                "chat_id": self.data.get("chat_id"),
                "chat_user_id": self.data.get("chat_user_id"),
                "chat_user_type": self.data.get("chat_user_type"),
                "application_id": self.data.get("application_id"),
                "ip_address": self.data.get("ip_address"),
                "source": self.data.get("source"),
                "debug": True,
            }
        ).chat(instance, base_to_response)


class ChatSerializers(serializers.Serializer):
    chat_id = serializers.UUIDField(required=True, label=_("Conversation ID"))
    chat_user_id = serializers.CharField(required=True, label=_("Client id"))
    chat_user_type = serializers.CharField(required=True, label=_("Client Type"))
    application_id = serializers.UUIDField(required=True, allow_null=True, label=_("Application ID"))
    debug = serializers.BooleanField(required=False, label=_("Debug"))
    ip_address = serializers.CharField(required=False, label=_("IP Address"), allow_null=True, allow_blank=True)
    source = serializers.JSONField(required=False, label=_("Source"))

    # ---------- 会话行（一次查询，全程复用） ----------
    def get_chat(self):
        """查询 Chat 行并缓存到实例，全流程只查一次（区分未查询/不存在）。"""
        cached = getattr(self, "_chat_cache", _CHAT_UNSET)
        if cached is _CHAT_UNSET:
            cached = QuerySet(Chat).filter(id=self.data.get("chat_id")).first()
            self._chat_cache = cached
        return cached

    # ---------- 校验 ----------
    def is_valid_chat(self):
        """
        会话不存在 → 视为新会话，后续 ensure_chat_row 惰性创建，无需前端传标记；
        会话已存在 → 校验归属（必须属于当前应用与当前对话用户），防止越权写入。
        debug 会话同样落库(execute_type=DEBUG)、同样按此校验，不再特殊放行。
        """
        chat = self.get_chat()
        if chat is None:
            return
        if str(chat.application_id) != str(self.data.get("application_id")) or str(chat.chat_user_id) != str(
            self.data.get("chat_user_id")
        ):
            raise ChatException(500, _("Conversation does not exist"))

    def is_valid_chat_record(self, chat_record_id):
        """
        带 chat_record_id（重答 / 表单续跑）时，该记录必须存在且属于当前会话。
        后续按记录 id 读取 workflow_context、回填 messages/details，都不再带 chat_id 条件，
        所以在这里拦住：否则可拿自己的 chat_id 读写别人会话的记录，或对不存在的记录空跑不落库。
        """
        if chat_record_id is None:
            return
        if not QuerySet(ChatRecord).filter(id=chat_record_id, chat_id=self.data.get("chat_id")).exists():
            raise ChatException(500, _("Conversation record does not exist"))

    def is_valid_intraday_access_num(self):
        """
        当日访问次数：校验与 +1 在同一条条件 UPDATE 里完成，由数据库保证原子性，
        并发请求不会在计数落库前一起放行；未更新到任何行即视为超限。debug 不计数。
        """
        chat_user_type = self.data.get("chat_user_type")
        if self.data.get("debug") or chat_user_type not in (
            ChatUserType.ANONYMOUS_USER.value,
            ChatUserType.CHAT_USER.value,
        ):
            return
        application_id = self.data.get("application_id")
        chat_user_id = self.data.get("chat_user_id")
        access_token = QuerySet(ApplicationAccessToken).filter(application_id=application_id).first()
        if access_token is None:
            return
        stats = QuerySet(ApplicationChatUserStats).filter(chat_user_id=chat_user_id, application_id=application_id)
        if not stats.exists():
            ApplicationChatUserStats(
                chat_user_id=chat_user_id,
                chat_user_type=chat_user_type,
                application_id=application_id,
                access_num=0,
                intraday_access_num=0,
            ).save()
        updated = stats.filter(intraday_access_num__lt=access_token.access_num).update(
            access_num=F("access_num") + 1,
            intraday_access_num=F("intraday_access_num") + 1,
        )
        if updated == 0:
            raise AppChatNumOutOfBoundsFailed(1002, _("The number of visits exceeds today's visits"))

    # ---------- application ----------
    def get_application(self):
        """debug 取 Application 本体；非 debug 取最新发布的 ApplicationVersion。"""
        application_id = self.data.get("application_id")
        if self.data.get("debug"):
            application = QuerySet(Application).filter(id=application_id).first()
            if application is None:
                raise ChatException(500, _("The application does not exist"))
        else:
            application = (
                QuerySet(ApplicationVersion).filter(application_id=application_id).order_by("-create_time")[0:1].first()
            )
            if application is None:
                raise ChatException(500, _("The application has not been published. Please use it after publishing."))
        return application

    def ensure_chat_row(self, question, asker):
        """Chat 行不存在则创建（debug 记为 DEBUG 类型），返回该行。复用 get_chat 的一次查询。"""
        chat = self.get_chat()
        if chat is not None:
            return chat
        chat = Chat(
            id=self.data.get("chat_id"),
            application_id=self.data.get("application_id"),
            abstract=(question or "")[0:1024],
            execute_type=ExecuteType.DEBUG if self.data.get("debug") else ExecuteType.CHAT,
            chat_user_id=self.data.get("chat_user_id"),
            chat_user_type=self.data.get("chat_user_type"),
            ip_address=self.data.get("ip_address"),
            source=self.data.get("source"),
            asker=asker,
        )
        chat.save()
        self._chat_cache = chat
        return chat

    def get_defaults_record(self, question):
        """构造一条占位 ChatRecord 的字段（workflow 完成后由 update_chat_record 回填）。"""
        # 前端按 type 渲染提问；MCP、OpenAI 兼容接口、触发器等入口不带 type，落库时统一补上
        question = {**(question if isinstance(question, dict) else {"content": question or ""}), "type": "QUESTION"}
        return {
            "chat_id": self.data.get("chat_id"),
            "problem_text": "",
            "answer_text": "",
            "details": {},
            "paragraph_list": [],
            "message_tokens": 0,
            "answer_tokens": 0,
            "answer_text_list": [[]],
            "run_time": 0,
            # index 现在用不上，字段 NOT NULL 故给常量 0
            "index": 0,
            "ip_address": self.data.get("ip_address") or "",
            "source": self.data.get("source"),
            "workflow_context": {},
            "question": question,
            "messages": [],
        }

    @staticmethod
    def _usage_from_details(details):
        """从节点详情列表汇总 token 用量：prompt=message_tokens, completion=answer_tokens。"""
        prompt_tokens = sum((d.get("message_tokens") or 0) for d in details if isinstance(d, dict))
        completion_tokens = sum((d.get("answer_tokens") or 0) for d in details if isinstance(d, dict))
        return {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}

    @staticmethod
    def update_chat_variable(chat_id, initial_chat_variable, chat_variable):
        """
        会话变量落库：只把本次运行改过的 key 合并进 Chat.meta（PG jsonb ||），
        不 SELECT、不整行 save，同一会话并发时也不会互相覆盖未改动的 key。
        """
        if not isinstance(chat_variable, dict):
            return
        changed = {k: v for k, v in chat_variable.items() if initial_chat_variable.get(k) != v}
        if not changed:
            return
        try:
            QuerySet(Chat).filter(id=chat_id).update(
                meta=RawSQL("COALESCE(meta, '{}'::jsonb) || %s::jsonb", [json.dumps(changed, ensure_ascii=False)])
            )
        except Exception as e:
            maxkb_logger.error(f"update chat variable error [{chat_id}]: {e}")

    @staticmethod
    def update_chat_record(chat_user_id, chat_record_id, workflow_context, messages, details, run_time):
        usage = ChatSerializers._usage_from_details(details)
        message_tokens = usage["prompt_tokens"]
        answer_tokens = usage["completion_tokens"]
        ChatUserTokenQuota.consume(chat_user_id, message_tokens + answer_tokens)
        QuerySet(ChatRecord).filter(id=chat_record_id).update(
            workflow_context=workflow_context,
            messages=messages,
            message_tokens=message_tokens,
            answer_tokens=answer_tokens,
            details=details,
            paragraph_list=ChatRecord.extract_paragraph_list(details),
            run_time=run_time,
        )

    # ---------- 执行 ----------
    def chat_work_flow(self, application, instance: dict, base_to_response):
        message_dict = instance.get("message")
        message = message_dict.get("content", "") if isinstance(message_dict, dict) else message_dict
        re_chat = instance.get("re_chat")
        stream = instance.get("stream")
        chat_id = self.data.get("chat_id")
        chat_user_id = self.data.get("chat_user_id")
        chat_user_type = self.data.get("chat_user_type")
        ip_address = self.data.get("ip_address")
        source = self.data.get("source")
        form_data = instance.get("form_data") or {}
        image_list = message_dict.get("image_list", []) if isinstance(message_dict, dict) else []
        video_list = message_dict.get("video_list", []) if isinstance(message_dict, dict) else []
        document_list = message_dict.get("document_list", []) if isinstance(message_dict, dict) else []
        audio_list = message_dict.get("audio_list", []) if isinstance(message_dict, dict) else []
        other_list = message_dict.get("other_list", []) if isinstance(message_dict, dict) else []
        workspace_id = application.workspace_id
        chat_record_id = instance.get("chat_record_id")
        position = instance.get("position")
        chunk_id = instance.get("chunk_id")
        debug = self.data.get("debug", False)
        default_model_setting = application.default_model_setting or {}

        # 对话用户信息（asker 取自 form_data）
        chat_user = resolve_chat_user(chat_user_id, chat_user_type, asker=form_data.get("asker"))
        chat_user_group = resolve_chat_user_group(chat_user)

        history_chat_record = ChatHistory(chat_id).load(exclude_record_id=chat_record_id)

        work_flow = get_work_flow(application)
        workflow = new_instance(work_flow, WorkflowType.APPLICATION)

        chat_record_id_str = str(uuid.uuid7()) if chat_record_id is None else str(chat_record_id)
        chat = self.ensure_chat_row(message, chat_user)
        # 会话变量：复用归属校验时已查出的 Chat 行，不额外查询
        chat_variable = dict(chat.meta) if isinstance(chat.meta, dict) else {}
        if chat_record_id is None:
            ChatRecord(id=chat_record_id_str, **self.get_defaults_record(message_dict)).save(force_insert=True)
            # 新提问刷新会话更新时间，历史列表按 update_time 倒序展示
            QuerySet(Chat).filter(id=chat_id).update(update_time=timezone.now())

        parameters = {
            "workflow_user_id": chat_user_id if debug else application.publish_user_id,
            "retrieval_identity": identity_from_server(chat_user_id, chat_user_type, debug),
            **root_context(
                chat_user_type, chat_user_id, WorkflowType.APPLICATION, self.data.get("application_id"), chat_id
            ),
            "history_chat_record": history_chat_record,
            "question": message,
            "chat_id": chat_id,
            "chat_record_id": chat_record_id_str,
            "stream": stream,
            "re_chat": re_chat,
            "chat_user_id": chat_user_id,
            "chat_user_type": chat_user_type,
            "ip_address": ip_address,
            "source": source,
            "workspace_id": workspace_id,
            "debug": debug,
            "chat_user": chat_user,
            "chat_user_group": chat_user_group,
            "application_id": str(self.data.get("application_id")),
            "form_data": form_data,
            "position": position,
            "chunk_id": chunk_id,
            "image_list": image_list or [],
            "document_list": document_list or [],
            "audio_list": audio_list or [],
            "video_list": video_list or [],
            "other_list": other_list or [],
            "default_model_setting": default_model_setting,
            "chat_variable": chat_variable,
        }

        result_queue = queue.Queue()
        aggregation = AggregationManager()

        def on_next(wf_manage, content):
            aggregation.aggregate(content)
            block = content.to_dict()
            get_message_queue().produce(chat_record_id_str, block)
            result_queue.put(("chunk", block))

        def on_complete(wf_manage, error):
            WorkflowRunRegistry.unregister(chat_record_id_str, str(chat_id))
            message_queue = get_message_queue()
            if error:
                result_queue.put(("error", error))
                failure = FailureContent(str(uuid_utils.uuid7()), str(error), Status.SUCCESS, None, None)
                # 错误信息随回答一起落库，刷新后仍能看到
                aggregation.aggregate(failure)
                message_queue.produce(chat_record_id_str, failure.to_dict())
            try:
                messages = aggregation.get_contents()
                old_details = None
                chat_record = None
                if chat_record_id is not None:
                    chat_record = QuerySet(ChatRecord).filter(id=chat_record_id).first()
                    if chat_record:
                        old_details = chat_record.details
                        if position and chat_record.messages:
                            messages = list({m.get("id"): m for m in [*chat_record.messages, *messages]}.values())
                details = wf_manage.get_details(position=position, old_details=old_details)
                run_time = time.time() - wf_manage.start_time
                self.update_chat_record(
                    chat_user_id, chat_record_id_str, wf_manage.context, messages, details, run_time
                )
                self.update_chat_variable(chat_id, chat_variable, wf_manage.context.get("chat"))
                ChatCountSerializer(data={"chat_id": chat_id}).update_chat()
                # 表单续跑时 message_dict.content 为空;保留原记录里的用户问题,避免 WORKFLOW 历史丢问题
                question = chat_record.question if (chat_record and chat_record.question) else message_dict
                ChatHistory(chat_id).append(
                    ChatRecord(
                        id=chat_record_id_str,
                        chat_id=chat_id,
                        question=question,
                        messages=messages,
                        details=details,
                        create_time=timezone.now(),
                    )
                )
                if not error and not debug and chat_record_id is None and wf_manage.signal != Signal.CANCELLED:
                    enqueue_round_memory(application, parameters["application_id"], chat_user_id, chat_record_id_str)
            except Exception as e:
                if not error:
                    result_queue.put(("error", e))
                    message_queue.produce(
                        chat_record_id_str,
                        FailureContent(str(uuid_utils.uuid7()), str(e), Status.SUCCESS, None, None).to_dict(),
                    )
            result_queue.put(("done", None))
            message_queue.produce_done(chat_record_id_str)
            # 正常结束不再需要运行归属。done 是异步写出的，删在它前面也安全：查不到归属时按存活处理，不会误判中断
            run_owner.unbind(chat_record_id_str)

        call_back = CallBack(on_next, on_complete)

        def get_start_node_fn(wf, wm):
            return get_start_node(wf, wm, WorkflowType.APPLICATION, position)

        # Form 提交（有 position 和 chat_record_id）：从历史 context 恢复
        if position and chat_record_id:
            work_flow_manage = WorkflowManage.from_context(
                get_context=lambda: load_debug_workflow_context(chat_record_id),
                workflow=workflow,
                parameters=parameters,
                workflow_type=WorkflowType.APPLICATION,
                call_back=call_back,
                get_start_node=get_start_node_fn,
            )
            if work_flow_manage is None:
                work_flow_manage = WorkflowManage(
                    workflow, parameters, WorkflowType.APPLICATION, call_back, get_start_node_fn
                )
        else:
            work_flow_manage = WorkflowManage(
                workflow, parameters, WorkflowType.APPLICATION, call_back, get_start_node_fn
            )

        init_chat_variable(work_flow_manage, workflow, chat_variable)
        work_flow_manage.start_node.workflow_manage = work_flow_manage
        WorkflowRunRegistry.register(chat_record_id_str, str(chat_id), work_flow_manage)
        # 登记运行所在的进程：进程异常退出后，续传方据其心跳过期判定中断
        run_owner.bind(chat_record_id_str)

        if stream:

            def prepare(item):
                msg_type, data = item
                if msg_type != "chunk":
                    return item
                frame = base_to_response.to_stream(chat_id, chat_record_id_str, data)
                return (msg_type, frame) if frame is not None else None

            def generate():
                work_flow_manage.run()
                while True:
                    msg_type, data = yield from _wait_for_stream_item(result_queue, prepare=prepare)
                    if msg_type == "done":
                        end_frame = base_to_response.to_stream_end(
                            chat_id,
                            chat_record_id_str,
                            usage=self._usage_from_details(work_flow_manage.get_details()),
                        )
                        if end_frame is not None:
                            yield "data: " + end_frame + "\n\n"
                        yield "data: [DONE]\n\n"
                        break
                    if msg_type == "error":
                        error_block = {"id": str(uuid.uuid7()), "type": "FAILURE", "content": str(data)}
                        frame = base_to_response.to_stream(chat_id, chat_record_id_str, error_block)
                        if frame is not None:
                            yield "data: " + frame + "\n\n"
                        yield "data: [DONE]\n\n"
                        break
                    if msg_type == "chunk":
                        yield "data: " + data + "\n\n"

            response = to_stream_response_simple(generate())
            response["X-Accel-Buffering"] = "no"
            return response
        else:
            work_flow_manage.run()
            while True:
                msg_type, data = result_queue.get()
                if msg_type == "done":
                    break
                if msg_type == "error":
                    raise data
            usage = self._usage_from_details(work_flow_manage.get_details())
            return base_to_response.to_block(chat_id, chat_record_id_str, aggregation.get_contents(), usage)

    # ---------- 前置校验 ----------
    def valid_access(self, instance: dict):
        """
        准入校验：会话归属 + 记录归属 + 应用可用，返回 application。
        失败时没有可写入的合法会话（越权 / 记录不属于该会话 / 应用不存在或未发布），直接抛出、不落库。
        """
        self.is_valid_chat()
        self.is_valid_chat_record(instance.get("chat_record_id"))
        return self.get_application()

    def valid_limit(self):
        """
        额度校验：token 配额 + 当日访问次数。失败由 chat 落库并按对话格式返回。
        访问次数校验会占用一次计数，放在最后，避免被其它校验拒绝的请求白白扣次数。
        """
        ChatUserTokenQuota.check_available(self.data.get("chat_user_id"))
        self.is_valid_intraday_access_num()

    def save_failure_record(self, instance: dict, chat_record_id, block: dict):
        """校验失败落库：惰性建 Chat 行，并写入一条以 FAILURE 块作为回答的 ChatRecord。"""
        chat_id = self.data.get("chat_id")
        message_dict = instance.get("message")
        question = message_dict.get("content", "") if isinstance(message_dict, dict) else message_dict
        form_data = instance.get("form_data") or {}
        chat_user = resolve_chat_user(
            self.data.get("chat_user_id"), self.data.get("chat_user_type"), asker=form_data.get("asker")
        )
        self.ensure_chat_row(question, chat_user)
        record = ChatRecord(id=chat_record_id, **{**self.get_defaults_record(message_dict), "messages": [block]})
        record.save(force_insert=True)
        QuerySet(Chat).filter(id=chat_id).update(update_time=timezone.now())
        ChatCountSerializer(data={"chat_id": chat_id}).update_chat()
        record.create_time = record.create_time or timezone.now()
        ChatHistory(chat_id).append(record)

    def chat_valid_failure(self, error: AppApiException, instance: dict, base_to_response: BaseToResponse):
        """
        校验失败的收口：落库 + 返回失败响应。
        - 落库：仅新提问（未带 chat_record_id）时写入；重答/表单续跑不覆盖已有记录。
        - 响应：与工作流运行出错一致，流式下发 FAILURE 帧后 [DONE]，非流式抛出原异常。
        """
        chat_id = self.data.get("chat_id")
        chat_record_id = instance.get("chat_record_id")
        chat_record_id_str = str(uuid.uuid7()) if chat_record_id is None else str(chat_record_id)
        # extra.code 标识是哪种校验失败（如 1002 访问次数超限），前端 FAILURE 聚合器会原样保留 extra
        block = FailureContent(
            str(uuid_utils.uuid7()), str(error.message), Status.SUCCESS, None, None, extra={"code": error.code}
        ).to_dict()
        if chat_record_id is None:
            try:
                self.save_failure_record(instance, chat_record_id_str, block)
            except Exception as e:
                # 落库失败不能盖掉校验失败本身，仍按校验失败返回
                maxkb_logger.error(f"save chat valid failure record error [{chat_id}]: {e}")
        if not instance.get("stream", True):
            raise error

        def generate():
            frame = base_to_response.to_stream(chat_id, chat_record_id_str, block)
            if frame is not None:
                yield "data: " + frame + "\n\n"
            yield "data: [DONE]\n\n"

        return to_stream_response_simple(generate())

    def chat(self, instance: dict, base_to_response: BaseToResponse = SystemToResponse()):
        self.is_valid(raise_exception=True)
        ChatMessageSerializers(data=instance).is_valid(raise_exception=True)
        application = self.valid_access(instance)
        try:
            self.valid_limit()
        except AppApiException as e:
            return self.chat_valid_failure(e, instance, base_to_response)
        return self.chat_work_flow(application, instance, base_to_response)


class OpenAIMessage(serializers.Serializer):
    content = serializers.CharField(required=True, label=_("content"))
    role = serializers.CharField(required=True, label=_("Role"))


class OpenAIInstanceSerializer(serializers.Serializer):
    messages = serializers.ListField(child=OpenAIMessage())
    chat_id = serializers.UUIDField(required=False, label=_("Conversation ID"))
    re_chat = serializers.BooleanField(required=False, label=_("Regenerate"))
    stream = serializers.BooleanField(required=False, label=_("Streaming Output"))


class OpenAIChatSerializer(serializers.Serializer):
    """OpenAI 兼容入口：走新 ChatSerializers + OpenaiToResponse，无 ChatInfo/缓存。"""

    application_id = serializers.UUIDField(required=True, label=_("Application ID"))
    chat_user_id = serializers.CharField(required=True, label=_("Client id"))
    chat_user_type = serializers.CharField(required=True, label=_("Client Type"))
    ip_address = serializers.CharField(required=False, label=_("IP Address"))
    source = serializers.JSONField(required=False, label=_("Source"))

    @staticmethod
    def get_message(instance):
        return instance.get("messages")[-1].get("content")

    def chat(self, instance: dict, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
            OpenAIInstanceSerializer(data=instance).is_valid(raise_exception=True)
        # 会话不存在则新开：新 ChatSerializers 会按 chat_id 惰性建 Chat 行，无需缓存
        chat_id = instance.get("chat_id") or str(uuid.uuid7())
        message = self.get_message(instance)
        return ChatSerializers(
            data={
                "chat_id": chat_id,
                "chat_user_id": self.data.get("chat_user_id"),
                "chat_user_type": self.data.get("chat_user_type"),
                "application_id": self.data.get("application_id"),
                "ip_address": self.data.get("ip_address"),
                "source": self.data.get("source"),
            }
        ).chat(
            {
                "message": {
                    "content": message,
                    "image_list": instance.get("image_list", []),
                    "document_list": instance.get("document_list", []),
                    "audio_list": instance.get("audio_list", []),
                    "video_list": instance.get("video_list", []),
                    "other_list": instance.get("other_list", []),
                },
                "re_chat": instance.get("re_chat", False),
                "stream": instance.get("stream", False),
                "form_data": instance.get("form_data", {}),
            },
            base_to_response=OpenaiToResponse(),
        )


# ==================== 会话创建 ====================


class OpenChatSerializers(serializers.Serializer):
    workspace_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Workspace ID"))
    application_id = serializers.UUIDField(required=True)
    chat_user_id = serializers.CharField(required=True, label=_("Client id"))
    chat_user_type = serializers.CharField(required=True, label=_("Client Type"))
    debug = serializers.BooleanField(required=True, label=_("Debug"))
    ip_address = serializers.CharField(required=False, label=_("IP Address"))
    source = serializers.JSONField(required=False, label=_("Source"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        application_id = self.data.get("application_id")
        query_set = QuerySet(Application).filter(id=application_id)
        if workspace_id:
            query_set = query_set.filter(workspace_id=workspace_id)
        if not query_set.exists():
            raise AppApiException(500, _("Application does not exist"))

    def open(self, chat_id=None):
        """新建会话：直接建 Chat 行（cache-free，无 ChatInfo）。SIMPLE/WORK_FLOW 一视同仁。"""
        self.is_valid(raise_exception=True)
        application_id = self.data.get("application_id")
        debug = self.data.get("debug")
        if not debug:
            published = (
                QuerySet(ApplicationVersion).filter(application_id=application_id).order_by("-create_time")[0:1].first()
            )
            if published is None:
                raise AppApiException(500, _("The application has not been published. Please use it after publishing."))
        chat_id = chat_id or str(uuid.uuid7())
        Chat(
            id=chat_id,
            application_id=application_id,
            abstract="新建对话",
            execute_type=ExecuteType.DEBUG if debug else ExecuteType.CHAT,
            chat_user_id=self.data.get("chat_user_id"),
            chat_user_type=self.data.get("chat_user_type"),
            ip_address=self.data.get("ip_address"),
            source=self.data.get("source"),
            asker=resolve_chat_user(self.data.get("chat_user_id"), self.data.get("chat_user_type")),
        ).save()
        return chat_id


# ==================== 运行中断 ====================


# 读队列时每批的条数
_QUEUE_READ_BATCH = 500


def _aggregate_streamed(mq, chat_record_id: str) -> list:
    """
    读完队列里已经流出的内容块，按正常结束时的规则聚合（与 on_complete 的 aggregation 结果一致）。
    USAGE、PROGRESS 等不可聚合的块会被跳过；单个块解析失败只跳过该块。
    """
    aggregation = AggregationManager()
    cursor = "0"
    while True:
        batch = mq.get_messages(chat_record_id, cursor, _QUEUE_READ_BATCH)
        for item in batch:
            try:
                aggregation.aggregate_dict(json.loads(item["data"]))
            except Exception as e:
                maxkb_logger.warning(f"Skip unreadable streamed block [{chat_record_id}] {item.get('id')}: {e}")
        if len(batch) < _QUEUE_READ_BATCH:
            return aggregation.get_contents()
        cursor = batch[-1]["id"]


def _merge_messages(saved: list, streamed: list) -> list:
    """
    库里已有的消息与队列聚合结果按 (id, type) 合并：同一块以队列为准、保留原位置，新块追加在后。
    进程恰好在写库之后、结束标记之前退出时，两边是同一批块，合并后不会重复。
    """
    merged = {}
    for message in [*saved, *streamed]:
        merged[(message.get("id"), message.get("type"))] = message
    return list(merged.values())


def interrupt_chat_record(chat_record_id: str) -> bool:
    """
    运行所在的进程已异常退出：往队列追加一条中断消息并结束；
    对话记录写入已经流出的回答（从队列聚合）和同一条中断消息。
    多个续传请求同时发现时只有一个会写入。
    """
    if not run_owner.claim_interrupt(chat_record_id):
        return False
    message = FailureContent(
        str(uuid_utils.uuid7()),
        str(_("The workflow was interrupted because the service stopped unexpectedly")),
        Status.SUCCESS,
        None,
        None,
    ).to_dict()
    mq = get_message_queue()
    # 先结束队列，让等待中的续传尽快收尾；之后读队列会读到这条中断消息，合并时按 (id, type) 去重
    mq.produce(chat_record_id, message)
    mq.produce_done(chat_record_id)
    try:
        streamed = _aggregate_streamed(mq, chat_record_id)
    except Exception as e:
        # 读不到已流出的内容也要写入中断消息，不能让记录一直停在运行中
        maxkb_logger.error(f"Read streamed blocks failed [{chat_record_id}]: {e}")
        streamed = []
    chat_record = (
        QuerySet(ChatRecord)
        .filter(id=chat_record_id)
        .only("id", "chat_id", "question", "messages", "details", "create_time")
        .first()
    )
    if chat_record is not None:
        chat_record.messages = _merge_messages(chat_record.messages or [], [*streamed, message])
        chat_record.save(update_fields=["messages"])
        ChatHistory(chat_record.chat_id).append(chat_record)
    return True


# ==================== 断点续传 ====================

# consume 桥接队列的上限：满了会反压 pump 线程，防止慢客户端把消息全堆进内存
_BRIDGE_MAXSIZE = 1000
# 续传的空闲上限（秒）：距上一条消息超过该时长才放弃等待，收到消息即重新计时。
# 运行是否存活由 RunOwnerWatch 判断，这里只是兜底；不超过队列 TTL，队列过期后再等也读不到新消息
_CONSUME_TIMEOUT = DEFAULT_TTL


# 续传被更新的续传挤掉时断开前发送的帧：只发给被挤掉的连接，不写入消息队列；前端据此保持未完成状态，不自动重连
_RESUME_REPLACED_FRAME = 'data: {"type": "REPLACED"}\n\n'


class _ResumeStopped(Exception):
    """续传已停止（客户端断开），用于让 pump 线程从 consume 回调中跳出"""


class ResumeSerializers(serializers.Serializer):
    workspace_id = serializers.CharField(required=False)
    application_id = serializers.UUIDField(required=True)
    chat_id = serializers.UUIDField(required=True)
    chat_record_id = serializers.UUIDField(required=True)

    def resume(self, request: Request, *, not_found_message=_("Chat record not found")):
        self.is_valid(raise_exception=True)
        chat_record_id = self.data["chat_record_id"]
        records = ChatRecord.objects.filter(
            id=chat_record_id,
            chat_id=self.data["chat_id"],
            chat__application_id=self.data["application_id"],
            chat__chat_user_id=str(request.user.id),
            chat__chat_user_type=request.user.type,
        )
        if "workspace_id" in self.data:
            records = records.filter(chat__application__workspace_id=self.data["workspace_id"])
        # 工作流运行前已创建占位记录，访问队列或占用续传名额前必须先校验归属。
        if not records.exists():
            return result.error(not_found_message)

        mq = get_message_queue()
        start_id = self._resolve_start_id(request)

        is_running = mq.exists(chat_record_id) and not mq.is_done(chat_record_id)

        if is_running:
            slot = ResumeSlot(chat_record_id)
            generator = self._stream_from_queue(mq, chat_record_id, start_id, slot)
        else:
            # 判断队列状态后再读消息，避免漏掉归属校验期间刚落库的回答。
            chat_record = records.only("messages").first()
            if chat_record is None:
                return result.error(not_found_message)
            generator = self._stream_from_db(chat_record, start_id)

        response = StreamingHttpResponse(
            generator,
            content_type="text/event-stream;charset=utf-8",
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response

    @staticmethod
    def _resolve_start_id(request: Request) -> str:
        """
        优先取 SSE 标准的 Last-Event-ID 头（浏览器 EventSource 断线重连会自动带上），
        兼容 body / query 里显式传的 last_event_id。取不到则从头开始。
        """
        candidate = (
            request.META.get("HTTP_LAST_EVENT_ID")
            or (request.data.get("last_event_id") if hasattr(request, "data") else None)
            or request.query_params.get("last_event_id")
        )
        candidate = (candidate or "").strip()
        return candidate or "0"

    @staticmethod
    def _sse(msg_id: str, msg_data: str) -> str:
        """
        带 id 字段的 SSE 帧：浏览器会把最后收到的 id 存进 Last-Event-ID，
        下次重连自动回传，从而实现断点续传。
        """
        return f"id: {msg_id}\ndata: {msg_data}\n\n"

    def _stream_from_queue(self, mq, chat_record_id: str, start_id: str, slot: ResumeSlot | None = None):
        """
        用后台线程跑阻塞式 consume，把回调桥接成 generator。
        复用 consume 已经处理好的 done 标记 / 尾部残留竞态，视图层不再重写收尾。
        slot 保证同一记录只保留最新的续传，被挤掉的续传发送 REPLACED 后断开，不发 [DONE]：运行并没有结束。
        """
        bridge: thread_queue.Queue = thread_queue.Queue(maxsize=_BRIDGE_MAXSIZE)
        done_sentinel = object()
        stop_event = threading.Event()
        # 运行所在的进程异常退出时，判定中断并写入结束标记，consume 随后读到中断消息正常结束，不必等到超时
        owner_watch = run_owner.RunOwnerWatch(chat_record_id, lambda: interrupt_chat_record(chat_record_id))

        def should_stop():
            if stop_event.is_set():  # 客户端断开时提前结束，省掉空转
                return True
            if slot is not None and slot.check_evicted():
                maxkb_logger.info(f"ResumeStream replaced by a newer resume [{chat_record_id}]")
                return True
            owner_watch.check()
            return False

        def put(item):
            if stop_event.is_set():
                raise _ResumeStopped()
            bridge.put(item)

        def on_done():
            try:
                put(done_sentinel)
            except _ResumeStopped:
                pass

        def pump():
            try:
                mq.consume(
                    queue_id=chat_record_id,
                    start_id=start_id,
                    on_message=lambda mid, data: put((mid, data)),
                    on_done=on_done,
                    timeout=_CONSUME_TIMEOUT,
                    should_stop=should_stop,
                )
            except _ResumeStopped:
                pass
            except Exception as e:
                maxkb_logger.error(f"ResumeStream pump error [{chat_record_id}]: {e}")
                # 兜底：即使 consume 内部异常也要放哨兵，避免 generator 永久阻塞
                try:
                    bridge.put_nowait(done_sentinel)
                except thread_queue.Full:
                    pass
            finally:
                # 判定中断时会在本线程查库写库；非请求线程的连接 Django 不会回收，这里主动关闭
                connection.close()

        if slot is not None:
            slot.acquire()
        release_connection_before_wait()
        worker = threading.Thread(target=pump, name=f"resume-{chat_record_id}", daemon=True)
        worker.start()

        try:
            while True:
                try:
                    # 略大于 consume timeout：正常情况下哨兵会先到，这里只防线程异常挂死
                    item = yield from _wait_for_stream_item(bridge, _CONSUME_TIMEOUT + 5)
                except thread_queue.Empty:
                    maxkb_logger.warning(f"ResumeStream bridge idle timeout [{chat_record_id}]")
                    break
                if item is done_sentinel:
                    break
                msg_id, msg_data = item
                yield self._sse(msg_id, msg_data)
            if slot is not None and slot.evicted:
                yield _RESUME_REPLACED_FRAME
            else:
                yield "data: [DONE]\n\n"
        finally:
            stop_event.set()
            if slot is not None:
                slot.release()
            try:
                while True:
                    bridge.get_nowait()
            except thread_queue.Empty:
                pass

    def _stream_from_db(self, chat_record, start_id: str):
        """
        已完成 / 不存在于队列：从库里读。
        若带了 Last-Event-ID，则跳过已发送过的部分（按落库时的消息 id 对齐）。
        """
        try:
            messages = chat_record.messages or []
            resuming = start_id and start_id != "0"
            passed = not resuming  # 无续传点则全部下发

            for msg in messages:
                msg_id = str(msg.get("id", "")) if isinstance(msg, dict) else ""

                if not passed:
                    # 尚未越过续传点：命中该 id 后，从下一条开始发
                    if msg_id and msg_id == start_id:
                        passed = True
                    continue

                yield self._sse(msg_id, json.dumps(msg, ensure_ascii=False))

            # 续传点在库里没匹配到（比如 id 体系不一致）：退化为整段重放，别让客户端收到空流
            if not passed:
                for msg in messages:
                    msg_id = str(msg.get("id", "")) if isinstance(msg, dict) else ""
                    yield self._sse(msg_id, json.dumps(msg, ensure_ascii=False))
        finally:
            yield "data: [DONE]\n\n"


# ==================== 语音 ====================


class TextToSpeechSerializers(serializers.Serializer):
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))

    def text_to_speech(self, instance):
        self.is_valid(raise_exception=True)
        application_id = self.data.get("application_id")
        application = QuerySet(Application).filter(id=application_id).first()
        return ApplicationOperateSerializer(
            data={"application_id": application_id, "user_id": application.user_id}
        ).text_to_speech(instance, False)


class SpeechToTextSerializers(serializers.Serializer):
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))

    def speech_to_text(self, instance):
        self.is_valid(raise_exception=True)
        application_id = self.data.get("application_id")
        application = QuerySet(Application).filter(id=application_id).first()
        return ApplicationOperateSerializer(
            data={"application_id": application_id, "user_id": application.user_id}
        ).speech_to_text(instance, False)
