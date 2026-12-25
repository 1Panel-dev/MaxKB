# coding=utf-8
"""
@project: MaxKB
@file:    knowledge_tool_node.py
@desc:    知识库工具节点：由用户指定调用 AI 对话节点知识库技能的四个函数之一，参数可引用上游变量或自定义。
"""

import threading

from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from langchain_core.tools import ToolException
from rest_framework import serializers

from application.workflow.common import WorkflowType
from application.workflow.execution_details import trim_for_details
from application.workflow.i_node import INode
from application.workflow.nodes.ai_chat_node.tools.knowledge import RetrievalFailure
from knowledge.models import Document
from knowledge.services.retrieval_stats import get_recall_tracker

from .impl import FUNCTIONS, get_function
from .impl.common import NodeRetrieval, is_empty, to_id_list


class KnowledgeToolParamSerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=["referencing", "custom"], label=_("Source"))
    value = serializers.JSONField(required=False, allow_null=True, label=_("Value"))


class KnowledgeToolNodeSerializer(serializers.Serializer):
    knowledge_id_list = serializers.ListField(
        required=True, child=serializers.UUIDField(required=True), label=_("Dataset id list")
    )
    search_scope_type = serializers.ChoiceField(
        required=False, choices=["custom", "referencing"], default="custom", label=_("search scope type")
    )
    search_scope_source = serializers.ChoiceField(
        required=False, choices=["document", "knowledge"], default="knowledge", label=_("search scope variable type")
    )
    search_scope_reference = serializers.ListField(required=False, default=list, label=_("search scope variable"))
    function_name = serializers.ChoiceField(required=True, choices=list(FUNCTIONS), label=_("Function name"))
    params = serializers.DictField(required=True, child=KnowledgeToolParamSerializer(), label=_("Tool parameters"))

    def validate(self, attrs):
        scope = "search_scope_reference" if attrs["search_scope_type"] == "referencing" else "knowledge_id_list"
        if not attrs[scope]:
            raise serializers.ValidationError({scope: _("This field is required.")})
        for param in get_function(attrs["function_name"]).params:
            if param.required and is_empty(attrs["params"].get(param.name, {}).get("value")):
                raise serializers.ValidationError({param.name: _("This field is required.")})
        return attrs


class KnowledgeToolNode(INode):
    serializer_class = KnowledgeToolNodeSerializer
    supported_workflow_type_list = [WorkflowType.APPLICATION, WorkflowType.KNOWLEDGE, WorkflowType.TOOL]
    type = "knowledge-tool-node"

    def __init__(self, node, workflow_manage, get_node_parameters):
        super().__init__(node, workflow_manage, get_node_parameters)
        self.cancel_event = threading.Event()

    def cancel(self):
        self.cancel_event.set()
        super().cancel()

    def execute(self):
        node_params = self.get_parameters()
        workflow_params = self.get_workflow_parameters()
        function_name = node_params.get("function_name")
        function = get_function(function_name)
        self.data["function_name"] = function_name
        try:
            result = self._call(function, node_params, workflow_params)
        except RetrievalFailure as e:
            raise ValueError(str(e).removeprefix("error: ")) from e
        except ToolException as e:
            # 智能体能自行纠正的错误作为结果返回，由它调整参数后重试
            result = f"error: {str(e).removeprefix('error: ')}"
        self.write_context("result", result)

    def _call(self, function, node_params, workflow_params):
        self.data["params"] = params = self._get_function_params(function, node_params.get("params") or {})
        knowledge_ids, document_ids = self._get_search_scope(node_params)
        retrieval = NodeRetrieval(
            knowledge_ids,
            workflow_params.get("workspace_id"),
            workflow_params,
            self.cancel_event,
            get_recall_tracker(self.workflow_manage),
            document_ids=document_ids,
        )
        return function.execute(retrieval, **params)

    def _get_search_scope(self, node_params):
        """
        检索范围与知识库检索节点一致：自定义知识库，或引用上游的知识库、文档列表。
        @return: (知识库 ID 列表, 文档 ID 列表，不限定文档时为 None)
        """
        if node_params.get("search_scope_type") != "referencing":
            return list(dict.fromkeys(str(i) for i in node_params.get("knowledge_id_list") or [])), None
        reference = node_params.get("search_scope_reference") or []
        value = self.workflow_manage.get_reference_field(reference[0], reference[1:]) if reference else None
        ids = [] if is_empty(value) else list(dict.fromkeys(to_id_list(value)))
        if node_params.get("search_scope_source") != "document":
            return ids, None
        knowledge_ids = QuerySet(Document).filter(id__in=ids).values_list("knowledge_id", flat=True).distinct()
        return [str(i) for i in knowledge_ids], ids

    def _get_function_params(self, function, node_params):
        result = {}
        for param in function.params:
            setting = node_params.get(param.name) or {}
            value = setting.get("value")
            if setting.get("source") == "referencing":
                value = self.workflow_manage.get_reference_field(value[0], value[1:]) if value else None
            elif isinstance(value, str):
                value = self.workflow_manage.generate_prompt(value)
            if not is_empty(value):
                result[param.name] = param.convert(param.name, value)
            elif param.required:
                raise ToolException(f"{param.name} is required")
        return result

    def get_details(self, index: int = 0, position: dict = None, old_details: dict = None, **kwargs):
        details = super().get_details(index, position, old_details, **kwargs)
        details.update(
            {
                "function_name": self.data.get("function_name"),
                "params": trim_for_details(self.data.get("params")),
                "result": trim_for_details(self.get_context("result")),
            }
        )
        return details
