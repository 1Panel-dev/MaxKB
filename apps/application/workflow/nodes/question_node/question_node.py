# coding=utf-8
"""
@project: MaxKB
@file： question_node.py
@desc:
"""

import asyncio
import re
import contextlib
from functools import reduce

from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from rest_framework import serializers

from application.workflow.common import AsyncRunner, WorkflowType
from application.workflow.content_type import ContentType
from application.workflow.i_node import INode
from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.message.struct.text_content import TextContent
from application.workflow.status import Status
from common.utils.count_tokens import count_local_tokens
from common.exception.app_exception import AppApiException
from models_provider.models import Model
from models_provider.tools import get_model_instance_by_model_workspace_id, get_model_credential


class QuestionNodeSerializer(serializers.Serializer):
    model_id = serializers.CharField(required=False, allow_blank=True, allow_null=True, label=_("Model id"))
    model_id_type = serializers.CharField(required=False, default="custom", label=_("Model id type"))
    model_id_reference = serializers.ListField(
        required=False, child=serializers.CharField(), allow_empty=True, label=_("Reference Field")
    )
    system = serializers.CharField(required=False, allow_blank=True, allow_null=True, label=_("Role Setting"))
    prompt = serializers.CharField(required=True, label=_("Prompt word"))
    dialogue_number = serializers.IntegerField(required=True, label=_("Number of multi-round conversations"))
    dialogue_type = serializers.CharField(required=False, allow_blank=True, allow_null=True, label=_("Context Type"))
    is_result = serializers.BooleanField(required=False, label=_("Whether to return content"))
    model_params_setting = serializers.DictField(required=False, label=_("Model parameter settings"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        # reference / default 在运行时才解析,此处只校验自定义模型
        if (self.data.get("model_id_type") or "custom") in ("reference", "default"):
            return
        model_id = self.data.get("model_id")
        if not model_id or not QuerySet(Model).filter(id=model_id).exists():
            raise AppApiException(500, _("The model of the node does not exist"))


def _get_default_model_params_setting(model_id):
    model = QuerySet(Model).filter(id=model_id).first()
    credential = get_model_credential(model.provider, model.model_type, model.model_name)
    model_params_setting = credential.get_model_params_setting_form(model.model_name).get_default_form_data()
    return model_params_setting


def _get_node_message(chat_record, runtime_node_id):
    """本节点在该轮对话中的问答:节点详情里的 question(生成的提示词)与 answer(优化后的问题)"""
    node_details = chat_record.get_node_details_runtime_node_id(runtime_node_id)
    if node_details is None:
        return []
    message_list = []
    question = node_details.get("question")
    if question:
        message_list.append(HumanMessage(content=question))
    answer = node_details.get("answer")
    if answer:
        message_list.append(AIMessage(content=answer))
    return message_list


def _get_workflow_message(chat_record):
    return [*chat_record.get_human_message(), *chat_record.get_ai_message()]


def _get_message(chat_record, dialogue_type, runtime_node_id):
    if dialogue_type == "WORKFLOW":
        return _get_workflow_message(chat_record)
    return _get_node_message(chat_record, runtime_node_id)


def _get_history_message(history_chat_record, dialogue_number, dialogue_type, runtime_node_id):
    start_index = len(history_chat_record) - dialogue_number
    history_message = reduce(
        lambda x, y: [*x, *y],
        [
            _get_message(history_chat_record[index], dialogue_type, runtime_node_id)
            for index in range(max(start_index, 0), len(history_chat_record))
        ],
        [],
    )
    for message in history_message:
        if isinstance(message.content, str):
            message.content = re.sub(r"<form_rander>.*?</form_rander>", "", message.content, flags=re.DOTALL)
    return history_message


class QuestionNode(INode):
    serializer_class = QuestionNodeSerializer
    supported_workflow_type_list = [WorkflowType.APPLICATION, WorkflowType.KNOWLEDGE, WorkflowType.TOOL]
    type = "question-node"

    def __init__(self, node, workflow_manage, get_node_parameters):
        super().__init__(node, workflow_manage, get_node_parameters)
        self.async_runner = AsyncRunner()

    def cancel(self):
        self.async_runner.cancel()
        super().cancel()

    def write(self, message: Content):
        """is_result 关闭时不向用户输出正文"""
        if message.type in (ContentType.TEXT, ContentType.HTML) and not self.get_parameters().get("is_result", False):
            return
        super().write(message)

    def execute(self):
        node_params = self.get_parameters()
        workflow_params = self.get_workflow_parameters()

        model_id = node_params.get("model_id")
        model_id_type = node_params.get("model_id_type", "custom")
        model_id_reference = node_params.get("model_id_reference")
        model_params_setting = node_params.get("model_params_setting")
        system = node_params.get("system", "")
        prompt = node_params.get("prompt", "")
        dialogue_number = node_params.get("dialogue_number", 0)
        # 新建节点由前端显式写入(默认 NODE);缺省只出现在旧数据中,沿用原先的工作流历史以保持行为不变
        dialogue_type = node_params.get("dialogue_type") or "WORKFLOW"

        workflow_type = self.get_workflow_type()
        if workflow_type in (WorkflowType.KNOWLEDGE, WorkflowType.TOOL):
            history_chat_record = []
            workspace_id = workflow_params.get("workspace_id")
        else:
            history_chat_record = workflow_params.get("history_chat_record", [])
            workspace_id = workflow_params.get("workspace_id")

        if model_id_type == "reference" and model_id_reference:
            reference_data = self.workflow_manage.get_reference_field(
                model_id_reference[0],
                model_id_reference[1:],
            )
            if reference_data and isinstance(reference_data, dict):
                model_id = reference_data.get("model_id")
                model_params_setting = reference_data.get("model_params_setting")

        if model_id_type == "default":
            default_model_setting = workflow_params.get("default_model_setting").get("LLM") or {}
            if default_model_setting and isinstance(default_model_setting, dict):
                model_id = default_model_setting.get("model_id")
                model_params_setting = default_model_setting.get("model_params_setting")

        if not model_id:
            raise Exception(_("Model is not allowed to be empty"))

        if model_params_setting is None and model_id:
            model_params_setting = _get_default_model_params_setting(model_id)

        chat_model = get_model_instance_by_model_workspace_id(model_id, workspace_id, **(model_params_setting or {}))

        history_message = _get_history_message(history_chat_record, dialogue_number, dialogue_type, self.get_node_id())
        self.data["history_message"] = [
            {"content": message.content, "role": message.type} for message in (history_message or [])
        ]

        question = HumanMessage(self.workflow_manage.generate_prompt(prompt))
        self.data["question"] = question.content

        system = self.workflow_manage.generate_prompt(system)
        self.data["system"] = system

        if system and len(system) > 0:
            message_list = [SystemMessage(system), *history_message, question]
        else:
            message_list = [*history_message, question]
        self.data["message_list"] = [{"content": m.content, "role": m.type} for m in message_list]

        self._check_cancelled()
        self.async_runner.run_async(
            lambda: self._stream_response(
                chat_model.astream(message_list),
                chat_model,
                message_list,
            )
        )

    async def _stream_response(self, response, chat_model, message_list):
        answer = ""
        try:
            async for chunk in response:
                self._check_cancelled()
                answer += chunk.content
                node_info = NodeInfo(self.get_node_id(), self.get_node_name(), Status.SUCCESS)
                self.write(
                    TextContent(
                        self.get_node_id(), chunk.content, Status.SUCCESS, node_info, Position(self.get_node_id())
                    )
                )
        # 无论正常结束、抛异常还是被取消中断,都落盘已累积内容并关闭 LLM 流式响应底层连接
        finally:
            await asyncio.to_thread(self._write_final_context, chat_model, message_list, answer)
            with contextlib.suppress(Exception):
                await response.aclose()

    def _write_final_context(self, chat_model, message_list, answer):
        message_tokens, answer_tokens = (
            count_local_tokens(message_list, answer)
            if self.async_runner.cancel_event.is_set()
            else (chat_model.get_num_tokens_from_messages(message_list), chat_model.get_num_tokens(answer))
        )
        self.data["message_tokens"] = message_tokens
        self.data["answer_tokens"] = answer_tokens
        self.write_context("answer", answer)

    def get_details(self, index: int = 0, position: dict = None, old_details: dict = None, **kwargs):
        details = super().get_details(index, position, old_details, **kwargs)
        details.update(
            {
                "question": self.data.get("question"),
                "answer": self.get_context("answer"),
                "system": self.data.get("system"),
                "message_tokens": self.data.get("message_tokens"),
                "answer_tokens": self.data.get("answer_tokens"),
                "history_message": self.data.get("history_message"),
            }
        )
        return details
