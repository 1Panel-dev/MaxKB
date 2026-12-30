# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： application.py
@date：2025/5/26 17:03
@desc:
"""

import asyncio
import base64
import hashlib
import json
import os
import pickle
import re
import tempfile
import zipfile
from collections import Counter
from functools import reduce
from typing import Dict, List
from uuid import UUID

import requests
import uuid_utils.compat as uuid
from application.workflow.common import new_instance, WorkflowType
from application.workflow.visibility_compat import normalize_workflow_visibility
from application.long_term_memory import schedule_extract_long_term_memory
from application.models.application import Application, ApplicationFolder, ApplicationTypeChoices, ApplicationVersion
from application.models.application_access_token import ApplicationAccessToken
from application.serializers.common import update_resource_mapping_by_application
from common import result
from folders.serializers.resource_move import validate_edit_folder, validate_move_folder
from common.cache_data.application_access_token_cache import del_application_access_token
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.db.search import native_page_search, native_search
from common.utils.workflow_reference import get_authorized_tool_ids
from common.exception.app_exception import AppApiException, BadRequest400, NotFound404
from common.field.common import UploadedFileField
from common.utils.common import (
    _remove_empty_lines,
    bytes_to_uploaded_file,
    generate_uuid,
    get_file_content,
    is_valid_uuid,
    restricted_loads,
)
from common.utils.logger import maxkb_logger
from common.utils.shared_resource_auth import filter_authorized_ids
from common.auth.constants.permission_constants import PermissionConstants
from common.utils.workflow_reference import authorized_resource_ids, require_authorized_ids
from common.utils.tool_code import ToolExecutor
from common.utils.url_validator import ALLOWED_CALLBACK_HOSTS, ALLOWED_DOWNLOAD_HOSTS, validate_trusted_url
from django.core import validators
from django.db import models, transaction
from django.db.models import Q, QuerySet
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from knowledge.models import File, FileSourceType, Knowledge, KnowledgeScope
from knowledge.serializers.common import BatchMoveSerializer, BatchSerializer
from knowledge.serializers.knowledge import KnowledgeModelSerializer, KnowledgeSerializer
from application.workflow.backend.sandbox_mcp import SandboxMCPBackend
from maxkb.conf import PROJECT_DIR
from maxkb.const import CONFIG
from models_provider.tools import get_model_instance_by_model_workspace_id, workspace_models
from portal.serializers.application import (
    ApplicationBatchPortalCategorySerializer,
    ApplicationBatchPortalSerializer,
    ApplicationPortalCategorySerializer,
    ApplicationPortalUpSerializer,
    append_category_ids,
    batch_portal_operate,
    edit_portal_categories,
    get_application_category_ids,
    portal_down,
    portal_up,
    validate_portal_categories,
)
from rest_framework import serializers, status
from rest_framework.utils.formatting import lazy_format
from system_manage.models import AuthTargetType, WorkspaceUserResourcePermission, WorkspaceUserGroupResourcePermission
from system_manage.models.resource_mapping import ResourceMapping
from system_manage.serializers.resource_mapping_serializers import ResourceMappingSerializer
from system_manage.serializers.user_resource_permission import UserResourcePermissionSerializer
from tools.models import Tool, ToolScope, ToolType, ToolWorkflow
from tools.serializers.tool import ToolExportModelSerializer
from trigger.models import Trigger, TriggerTask
from users.models import User
from users.serializers.user import is_workspace_manage_permission_read


def _workflow_nodes_with_path(work_flow, parent_path=()):
    for node in (work_flow or {}).get("nodes", []) or []:
        node_data = (node.get("properties") or {}).get("node_data") or {}
        node_id = node.get("id")
        path = (*parent_path, node_id) if parent_path is not None and isinstance(node_id, str) and node_id else None
        yield path, node, node_data
        if node.get("type") == "loop-node":
            yield from _workflow_nodes_with_path(node_data.get("loop_body"), path)


def _workflow_nodes(work_flow):
    for _path, node, node_data in _workflow_nodes_with_path(work_flow):
        yield node, node_data


def workflow_model_fields(work_flow, default_model_setting=None):
    for node, node_data in _workflow_nodes(work_flow):
        for field in ("model_id", "stt_model_id", "tts_model_id", "long_term_model_id", "reranker_model_id"):
            if node_data.get(field):
                name = (node.get("properties") or {}).get("stepName") or node.get("id") or node.get("type")
                yield node_data, field, name
    for model_type, setting in (default_model_setting or {}).items():
        if isinstance(setting, dict) and setting.get("model_id"):
            yield setting, "model_id", f"{_('Default model setting')} ({model_type})"


def model_uuid(value):
    try:
        return UUID(str(value))
    except ValueError:
        return None


def unavailable_model_ids(workspace_id, model_ids):
    requested = {model_uuid(value) for value in model_ids}
    if not requested:
        return set()
    return requested.difference(workspace_models(workspace_id).filter(pk__in=requested).values_list("pk", flat=True))


APPLICATION_MODEL_FIELDS = {
    "model_id": _("Model"),
    "stt_model_id": _("Speech recognition model ID"),
    "tts_model_id": _("Text to speech model ID"),
    "long_term_model_id": _("Long-term memory model"),
}

# A node can retain its custom selection when it switches to a default or a variable.
NODE_MODEL_SELECTION = {
    "ai-chat-node": ("model_id", "LLM"),
    "llm-node": ("model_id", "LLM"),
    "intent-node": ("model_id", "LLM"),
    "question-node": ("model_id", "LLM"),
    "parameter-extraction-node": ("model_id", "LLM"),
    "image-understand-node": ("model_id", "IMAGE"),
    "video-understand-node": ("model_id", "IMAGE"),
    "image-generate-node": ("model_id", "TTI"),
    "text-to-video-node": ("model_id", "TTV"),
    "image-to-video-node": ("model_id", "ITV"),
    "speech-to-text-node": ("stt_model_id", "STT"),
    "text-to-speech-node": ("tts_model_id", "TTS"),
    "reranker-node": ("reranker_model_id", "RERANKER"),
}


def node_model_sources(node, data, base_node):
    if node is base_node:
        yield "stt_model_id", "STT", data.get("stt_model_id_type", "custom") if data.get("stt_model_enable") else "off"
        yield "tts_model_id", "TTS", data.get("tts_type", "CUSTOM") if data.get("tts_model_enable") else "off"
        yield (
            "long_term_model_id",
            "LLM",
            data.get("long_term_model_id_type", "custom") if data.get("long_term_enable") else "off",
        )
    elif selection := NODE_MODEL_SELECTION.get(node.get("type")):
        field, model_type = selection
        source = data.get(field + "_type")
        if source == "default" or (source == "reference" and data.get(field + "_reference")):
            yield field, model_type, source


def clear_inactive_model_bindings(application, missing, stored_defaults):
    defaults = application.default_model_setting or {}
    base_node = get_base_node_work_flow(application.work_flow or {})
    used_defaults = set()
    for node, data in _workflow_nodes(application.work_flow):
        for field, model_type, source in node_model_sources(node, data, base_node):
            setting = {}
            if source in ("default", "DEFAULT"):
                used_defaults.add(model_type)
                setting = defaults.get(model_type)
                # Several nodes fall back to the custom ID when no default is configured.
                if not isinstance(setting, dict) or not setting.get("model_id"):
                    continue
            elif source not in ("reference", "off", "BROWSER"):
                continue
            stale_selection = data.get(field) and model_uuid(data[field]) in missing
            if stale_selection:
                data[field] = None
            # Base-node selections are also copied to columns used by the speech
            # and memory services. Drop or replace an unavailable copy as well.
            if node is not base_node:
                continue
            bound_id = getattr(application, field)
            if stale_selection or (bound_id and model_uuid(bound_id) in missing):
                setattr(application, field, setting.get("model_id"))
                setattr(
                    application,
                    field.removesuffix("_id") + "_params_setting",
                    setting.get("model_params_setting") or {},
                )

    # Permit an obsolete, unused default to disappear on save. A newly submitted
    # default is still an explicit binding, even before a node starts using it.
    for model_type, setting in defaults.items():
        previous = stored_defaults.get(model_type)
        if model_type in used_defaults or not isinstance(setting, dict) or not isinstance(previous, dict):
            continue
        model_id = setting.get("model_id")
        if model_id and model_id == previous.get("model_id") and model_uuid(model_id) in missing:
            setting["model_id"] = None


def validate_application_models(application, *, editing=False, stored_defaults=None):
    fields = list(workflow_model_fields(application.work_flow, application.default_model_setting))
    model_ids = [getattr(application, field) for field in APPLICATION_MODEL_FIELDS if getattr(application, field)]
    model_ids.extend(data[field] for data, field, _name in fields)
    missing = unavailable_model_ids(application.workspace_id, model_ids)
    if not missing:
        return
    if application.type == ApplicationTypeChoices.WORK_FLOW and stored_defaults is not None:
        clear_inactive_model_bindings(application, missing, stored_defaults)
    bindings = [(data[field], name) for data, field, name in fields]
    bindings.extend((getattr(application, field), label) for field, label in APPLICATION_MODEL_FIELDS.items())
    locations = dict.fromkeys(
        str(name or _("Model")) for value, name in bindings if value and model_uuid(value) in missing
    )
    if not locations:
        return
    if editing:
        message = _("Select an available model for: {locations}").format(locations=", ".join(locations))
        raise BadRequest400(400, message)
    raise NotFound404(404, _("Model does not exist"))


def clear_unavailable_workflow_models(work_flow, workspace_id, default_model_setting=None):
    fields = list(workflow_model_fields(work_flow, default_model_setting))
    missing = unavailable_model_ids(workspace_id, (data[field] for data, field, _name in fields))
    for data, field, _name in fields:
        if model_uuid(data[field]) in missing:
            data[field] = None


def get_speech_model(model_id, workspace_id, field, params):
    try:
        return get_model_instance_by_model_workspace_id(model_id, workspace_id, **params)
    except NotFound404 as exc:
        message = _("Select an available model for: {locations}").format(locations=APPLICATION_MODEL_FIELDS[field])
        raise BadRequest400(400, message) from exc


TOOL_ID_LIST_FIELDS = ("tool_ids", "skill_tool_ids", "mcp_tool_ids")
SKILL_BINDING_FIELDS = (*TOOL_ID_LIST_FIELDS, "application_ids")


def _tool_bindings(instance: Dict):
    """按节点路径、技能分组和工具 ID 标识绑定。空路径表示顶层，None 表示始终校验个人权限。"""

    def collect(data, path):
        for field in TOOL_ID_LIST_FIELDS:
            for tool_id in data.get(field) or []:
                yield path, field, str(tool_id)
        if data.get("mcp_tool_id"):
            # AI 对话节点打开旧草稿时会把单个 MCP 转为列表。
            yield path or None, "mcp_tool_ids", str(data["mcp_tool_id"])

    yield from collect(instance, ())
    for path, node, data in _workflow_nodes_with_path(instance.get("work_flow")):
        if data.get("tool_lib_id"):
            yield None, "tool_lib_id", str(data["tool_lib_id"])
        yield from collect(data, path if node.get("type") == "ai-chat-node" else None)


def get_bound_tool_ids(instance: Dict) -> List[str]:
    return list({tool_id for _, _, tool_id in _tool_bindings(instance)})


def _application_bindings(instance: Dict):
    for app_id in instance.get("application_ids") or []:
        yield (), "application_ids", str(app_id)
    for path, node, data in _workflow_nodes_with_path(instance.get("work_flow")):
        if data.get("application_id"):
            # 独立的智能体节点仍需完整校验。
            yield None, "application_id", str(data["application_id"])
        binding_path = path if node.get("type") == "ai-chat-node" else None
        for app_id in data.get("application_ids") or []:
            yield binding_path, "application_ids", str(app_id)


def get_bound_application_ids(instance: Dict) -> List[str]:
    return list({app_id for _, _, app_id in _application_bindings(instance)})


def _split_binding_ids(submitted, stored) -> tuple[set[str], set[str]]:
    """只允许简易智能体和 AI 对话节点在原位置保留已有的技能绑定。"""
    current = Counter(submitted)
    if not current:
        return set(), set()
    previous = Counter(binding for binding in stored if binding[0] is not None)
    # 先按绑定位置和次数求差，再按 ID 去重。同一资源出现在新位置时仍需个人授权。
    added = {pk for _, _, pk in current - previous}
    retained = {pk for _, _, pk in current} - added
    return added, retained


def clear_unavailable_ai_chat_tools(work_flow, workspace_id):
    # v2 草稿可能残留已删除或不再共享给该工作空间的工具。仅按工作空间过滤，
    # 不因当前编辑者缺少个人权限而删除有效绑定。
    chat_nodes = [data for node, data in _workflow_nodes(work_flow) if node.get("type") == "ai-chat-node"]
    tool_ids = {pk for data in chat_nodes for pk in get_bound_tool_ids(data)}
    if not tool_ids:
        return
    available = set(filter_authorized_ids("tool", [pk for pk in tool_ids if is_valid_uuid(pk)], workspace_id))
    for data in chat_nodes:
        if data.get("mcp_tool_id") and str(data["mcp_tool_id"]) not in available:
            data.pop("mcp_tool_id")
        for field in TOOL_ID_LIST_FIELDS:
            if data.get(field):
                data[field] = [pk for pk in data[field] if str(pk) in available]


def get_authorized_application_ids(user_id: str, workspace_id: str, application_ids: List[str]) -> List[str]:
    if not application_ids:
        return []
    return authorized_resource_ids(
        Application.objects.filter(id__in=application_ids),
        user_id,
        workspace_id,
        "application",
        PermissionConstants.APPLICATION_READ,
    )


def validate_application_bindings(user_id, workspace_id, instance):
    ids = get_bound_application_ids(instance)
    require_authorized_ids(ids, get_authorized_application_ids(user_id, workspace_id, ids))


def validate_bound_tool_permissions(
    user_id: str, workspace_id: str, instance: Dict, *, stored_application: Application | None = None
):
    """新增工具或子智能体绑定校验个人权限，原位保留的绑定仍需对当前工作空间可用。"""
    stored = {}
    if stored_application is not None and stored_application.workspace_id == workspace_id:
        if stored_application.type == ApplicationTypeChoices.SIMPLE:
            stored = {field: getattr(stored_application, field) for field in SKILL_BINDING_FIELDS}
        else:
            stored = {"work_flow": stored_application.work_flow}

    added, retained = _split_binding_ids(_tool_bindings(instance), _tool_bindings(stored))
    unauthorized_tool_ids = set()
    if added:
        unauthorized_tool_ids = added.difference(get_authorized_tool_ids(user_id, workspace_id, list(added)))
    if retained:
        available = filter_authorized_ids("tool", [pk for pk in retained if is_valid_uuid(pk)], workspace_id)
        unauthorized_tool_ids.update(retained.difference(available))
    if unauthorized_tool_ids:
        message = lazy_format(
            _("No permission to use tool(s): {tool_ids}"), tool_ids=", ".join(sorted(unauthorized_tool_ids))
        )
        raise AppApiException(403, str(message))

    _validate_child_bindings(user_id, workspace_id, _application_bindings(instance), _application_bindings(stored))


def _validate_child_bindings(user_id, workspace_id, submitted, stored):
    added, retained = _split_binding_ids(submitted, stored)
    unauthorized_application_ids = set()
    if added:
        unauthorized_application_ids = added.difference(
            get_authorized_application_ids(user_id, workspace_id, list(added))
        )
    if retained:
        available = Application.objects.filter(
            workspace_id=workspace_id, pk__in=[pk for pk in retained if is_valid_uuid(pk)]
        ).values_list("pk", flat=True)
        unauthorized_application_ids.update(retained.difference(map(str, available)))
    if unauthorized_application_ids:
        message = lazy_format(
            _("No permission to use application(s): {application_ids}"),
            application_ids=", ".join(sorted(unauthorized_application_ids)),
        )
        raise AppApiException(403, str(message))


def _published_child_bindings(application):
    # 发布前的草稿可能由其他人保存，只有同一智能体上一发布版本的原位绑定可以沿用。
    previous = (
        ApplicationVersion.objects.filter(application_id=application.pk)
        .only("workspace_id", "type", "application_ids", "work_flow")
        .order_by("-create_time")
        .first()
    )
    if not previous or previous.workspace_id != application.workspace_id or previous.type != application.type:
        return
    if previous.type == ApplicationTypeChoices.SIMPLE:
        yield from _application_bindings({"application_ids": previous.application_ids})
    else:
        yield from _application_bindings({"work_flow": previous.work_flow})


def get_base_node_work_flow(work_flow):
    node_list = work_flow.get("nodes") or []
    base_node_list = [node for node in node_list if node.get("id") == "base-node"]
    if len(base_node_list) > 0:
        return base_node_list[-1]
    return None


def hand_node(node, update_tool_map):
    if node.get("type") == "application-node":
        # 导入包不包含子智能体，保留节点和连线作为不可用占位。
        properties = node.get("properties", {})
        properties.get("node_data", {}).pop("application_id", None)
        properties["status"] = 500
    if node.get("type") == "tool-lib-node":
        tool_lib_id = node.get("properties", {}).get("node_data", {}).get("tool_lib_id") or ""
        node.get("properties", {}).get("node_data", {})["tool_lib_id"] = update_tool_map.get(tool_lib_id, tool_lib_id)
    if node.get("type") == "search-knowledge-node":
        node.get("properties", {}).get("node_data", {})["knowledge_id_list"] = []
    if node.get("type") == "knowledge-tool-node":
        node_data = node.get("properties", {}).get("node_data", {})
        node_data["knowledge_id_list"] = []
        node_data["knowledge_list"] = []
    if node.get("type") == "ai-chat-node":
        node_data = node.get("properties", {}).get("node_data", {})
        # 导入包不包含知识库，与知识库检索节点一致，清空关联
        node_data["skill_knowledge_ids"] = []
        node_data["skill_knowledge_list"] = []

        mcp_tool_ids = node_data.get("mcp_tool_ids") or []
        node_data["mcp_tool_ids"] = [update_tool_map.get(tool_id, tool_id) for tool_id in mcp_tool_ids]

        skill_tool_ids = node_data.get("skill_tool_ids") or []
        node_data["skill_tool_ids"] = [update_tool_map.get(tool_id, tool_id) for tool_id in skill_tool_ids]

        tool_ids = node_data.get("tool_ids") or []
        node_data["tool_ids"] = [update_tool_map.get(tool_id, tool_id) for tool_id in tool_ids]

    if node.get("type") == "mcp-node":
        mcp_tool_id = node.get("properties", {}).get("node_data", {}).get("mcp_tool_id") or ""
        node.get("properties", {}).get("node_data", {})["mcp_tool_id"] = update_tool_map.get(mcp_tool_id, mcp_tool_id)
    if node.get("type") == "tool-workflow-lib-node":
        tool_lib_id = node.get("properties", {}).get("node_data", {}).get("tool_lib_id") or ""
        node.get("properties", {}).get("node_data", {})["tool_lib_id"] = update_tool_map.get(tool_lib_id, tool_lib_id)


def update_form_knowledge_fields(workflow):
    if workflow is None:
        return
    for node in workflow.get("nodes", []):
        if node.get("type") == "form-node":
            form_field_list = node.get("properties", {}).get("node_data", {}).get("form_field_list", [])
            for field in form_field_list:
                if field.get("input_type") != "Knowledge":
                    continue
                knowledge_list = field.get("attrs", {}).get("knowledge_list", [])
                knowledge_id_list = [
                    str(knowledge.get("id")) for knowledge in knowledge_list if knowledge.get("id") is not None
                ]
                current_knowledge_dict = {
                    str(knowledge.id): knowledge
                    for knowledge in QuerySet(Knowledge).filter(id__in=list(set(knowledge_id_list)))
                }
                refreshed_knowledge_list = []
                for knowledge in knowledge_list:
                    current_knowledge = current_knowledge_dict.get(str(knowledge.get("id")))
                    if current_knowledge is None:
                        refreshed_knowledge_list.append(knowledge)
                    else:
                        refreshed_knowledge_list.append(
                            {
                                **knowledge,
                                "name": current_knowledge.name,
                                "type": current_knowledge.type,
                                "embedding_model_id": current_knowledge.embedding_model_id,
                            }
                        )
                field.setdefault("attrs", {})["knowledge_list"] = refreshed_knowledge_list
        if node.get("type") == "loop-node":
            update_form_knowledge_fields(node.get("properties", {}).get("node_data", {}).get("loop_body") or {})


class MKInstance:
    def __init__(self, application: dict, function_lib_list: List[dict], version: str, tool_list: List[dict]):
        self.application = application
        self.function_lib_list = function_lib_list
        self.version = version
        self.tool_list = tool_list

    def get_tool_list(self):
        return [*(self.tool_list or []), *(self.function_lib_list or [])]


# 技能区回显知识库所需的字段
SKILL_KNOWLEDGE_FIELDS = ("id", "name", "type", "embedding_model_id")


class ApplicationSerializerModel(serializers.ModelSerializer):
    class Meta:
        model = Application
        fields = "__all__"


class NoReferencesChoices(models.TextChoices):
    """订单类型"""

    ai_questioning = "ai_questioning", "ai回答"
    designated_answer = "designated_answer", "指定回答"


class NoReferencesSetting(serializers.Serializer):
    status = serializers.ChoiceField(required=True, choices=NoReferencesChoices.choices, label=_("No reference status"))
    value = serializers.CharField(required=True, label=_("Prompt word"))


class KnowledgeSettingSerializer(serializers.Serializer):
    top_n = serializers.FloatField(required=True, max_value=10000, min_value=1, label=_("Reference segment number"))
    similarity = serializers.FloatField(required=True, max_value=1, min_value=0, label=_("Acquaintance"))
    max_paragraph_char_number = serializers.IntegerField(
        required=True, min_value=500, max_value=100000, label=_("Maximum number of quoted characters")
    )
    search_mode = serializers.CharField(
        required=True,
        validators=[
            validators.RegexValidator(
                regex=re.compile("^embedding|keywords|blend$"),
                message=_("The type only supports embedding|keywords|blend"),
                code=500,
            )
        ],
        label=_("Retrieval Mode"),
    )

    no_references_setting = NoReferencesSetting(required=True, label=_("Segment settings not referenced"))


class KnowledgeAssociation(serializers.Serializer):
    user_id = serializers.UUIDField(required=True, label=_("User ID"))
    knowledge_id_list = serializers.ListSerializer(
        required=False,
        child=serializers.UUIDField(required=True, label=_("Knowledge base id")),
        label=_("Knowledge Base List"),
    )

    def is_valid(self, *, raise_exception=True):
        super().is_valid(raise_exception=True)
        user_id = self.data.get("user_id")
        knowledge_id_list = list(set(self.data.get("knowledge_id_list", [])))
        exist_knowledge_id_list = [
            str(knowledge.id) for knowledge in QuerySet(Knowledge).filter(id__in=knowledge_id_list, user_id=user_id)
        ]
        for knowledge_id in knowledge_id_list:
            if not exist_knowledge_id_list.__contains__(knowledge_id):
                raise AppApiException(500, f"{_('The knowledge base id does not exist')}【{knowledge_id}】")


class ModelSettingSerializer(serializers.Serializer):
    prompt = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=102400, label=_("Prompt word")
    )
    system = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=102400, label=_("Role prompts")
    )
    no_references_prompt = serializers.CharField(
        required=True, max_length=102400, allow_null=True, allow_blank=True, label=_("No citation segmentation prompt")
    )
    reasoning_content_enable = serializers.BooleanField(required=False, label=_("Thinking process switch"))
    reasoning_content_start = serializers.CharField(
        required=False,
        allow_null=True,
        default="<think>",
        allow_blank=True,
        max_length=256,
        trim_whitespace=False,
        label=_("The thinking process begins to mark"),
    )
    reasoning_content_end = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        default="</think>",
        max_length=256,
        trim_whitespace=False,
        label=_("End of thinking process marker"),
    )


class ApplicationCreateSerializer(serializers.Serializer):
    class ApplicationResponse(serializers.ModelSerializer):
        class Meta:
            model = Application
            fields = "__all__"

    class WorkflowRequest(serializers.Serializer):
        name = serializers.CharField(required=True, max_length=64, min_length=1, label=_("Application Name"))
        desc = serializers.CharField(
            required=False,
            allow_null=True,
            allow_blank=True,
            max_length=256,
            min_length=1,
            label=_("Application Description"),
        )
        work_flow = serializers.DictField(required=True, label=_("Workflow Objects"))
        prologue = serializers.CharField(
            required=False, allow_null=True, allow_blank=True, max_length=102400, label=_("Opening remarks")
        )
        folder_id = serializers.CharField(required=True, label=_("folder id"))

        @staticmethod
        def to_application_model(user_id: str, workspace_id: str, application: Dict):
            default_workflow = application.get("work_flow")
            for node in default_workflow.get("nodes"):
                if node.get("id") == "base-node":
                    node.get("properties")["node_data"]["desc"] = application.get("desc")
                    node.get("properties")["node_data"]["name"] = application.get("name")
                    node.get("properties")["node_data"]["prologue"] = application.get("prologue")
            return Application(
                id=uuid.uuid7(),
                name=application.get("name"),
                desc=application.get("desc"),
                workspace_id=workspace_id,
                folder_id=application.get("folder_id", application.get("workspace_id")),
                prologue="",
                dialogue_number=0,
                user_id=user_id,
                model_id=None,
                knowledge_setting={},
                model_setting={},
                problem_optimization=False,
                type=ApplicationTypeChoices.WORK_FLOW,
                stt_model_enable=application.get("stt_model_enable", False),
                stt_model_id=application.get("stt_model_id", application.get("stt_model")) or None,
                tts_model_id=application.get("tts_model_id", application.get("tts_model")) or None,
                tts_model_enable=application.get("tts_model_enable", False),
                tts_model_params_setting=application.get("tts_model_params_setting", {}),
                tts_type=application.get("tts_type", "BROWSER"),
                file_upload_enable=application.get("file_upload_enable", False),
                file_upload_setting=application.get("file_upload_setting", {}),
                work_flow=default_workflow,
                default_model_setting=application.get("default_model_setting", {}),
            )

    class SimplateRequest(serializers.Serializer):
        name = serializers.CharField(required=True, max_length=64, min_length=1, label=_("application name"))
        desc = serializers.CharField(
            required=False,
            allow_null=True,
            allow_blank=True,
            max_length=256,
            min_length=1,
            label=_("application describe"),
        )
        folder_id = serializers.CharField(required=True, label=_("folder id"))
        model_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Model"))
        dialogue_number = serializers.IntegerField(
            required=True, min_value=0, max_value=1024, label=_("Historical chat records")
        )
        prologue = serializers.CharField(
            required=False, allow_null=True, allow_blank=True, max_length=40960, label=_("Opening remarks")
        )
        knowledge_id_list = serializers.ListSerializer(
            required=False,
            child=serializers.UUIDField(required=True),
            allow_null=True,
            label=_("Related Knowledge Base"),
        )
        # 数据集相关设置
        knowledge_setting = KnowledgeSettingSerializer(required=True)
        # 模型相关设置
        model_setting = ModelSettingSerializer(required=True)
        # 问题补全
        problem_optimization = serializers.BooleanField(required=True, label=_("Question completion"))
        problem_optimization_prompt = serializers.CharField(
            required=False, max_length=102400, label=_("Question completion prompt")
        )
        # 应用类型
        type = serializers.CharField(
            required=True,
            label=_("Application Type"),
            validators=[
                validators.RegexValidator(
                    regex=re.compile("^SIMPLE|WORK_FLOW$"),
                    message=_("Application type only supports SIMPLE|WORK_FLOW"),
                    code=500,
                )
            ],
        )
        model_params_setting = serializers.DictField(required=False, label=_("Model parameters"))

        tts_model_enable = serializers.BooleanField(required=False, label=_("Voice playback enabled"))

        tts_model_id = serializers.UUIDField(required=False, allow_null=True, label=_("Voice playback model ID"))

        tts_type = serializers.CharField(required=False, label=_("Voice playback type"))

        tts_autoplay = serializers.BooleanField(required=False, label=_("Voice playback autoplay"))

        stt_model_enable = serializers.BooleanField(required=False, label=_("Voice recognition enabled"))

        stt_model_id = serializers.UUIDField(required=False, allow_null=True, label=_("Speech recognition model ID"))

        stt_autosend = serializers.BooleanField(required=False, label=_("Voice recognition automatic transmission"))

        def is_valid(self, *, user_id=None, raise_exception=False):
            super().is_valid(raise_exception=True)
            KnowledgeAssociation(
                data={
                    "user_id": user_id,
                    "knowledge_id_list": self.data.get("knowledge_id_list"),
                }
            ).is_valid()

        @staticmethod
        def to_application_model(user_id: str, workspace_id: str, application: Dict):
            return Application(
                id=uuid.uuid7(),
                name=application.get("name"),
                desc=application.get("desc"),
                workspace_id=workspace_id,
                prologue=application.get("prologue"),
                dialogue_number=application.get("dialogue_number", 0),
                user_id=user_id,
                model_id=application.get("model_id"),
                folder_id=application.get("folder_id", application.get("workspace_id")),
                knowledge_setting=application.get("knowledge_setting"),
                model_setting=application.get("model_setting"),
                problem_optimization=application.get("problem_optimization"),
                type=ApplicationTypeChoices.SIMPLE,
                model_params_setting=application.get("model_params_setting", {}),
                problem_optimization_prompt=application.get("problem_optimization_prompt", None),
                stt_model_enable=application.get("stt_model_enable", False),
                stt_model_id=application.get("stt_model_id", application.get("stt_model")) or None,
                stt_autosend=application.get("stt_autosend", False),
                tts_model_id=application.get("tts_model_id", application.get("tts_model")) or None,
                tts_model_enable=application.get("tts_model_enable", False),
                tts_model_params_setting=application.get("tts_model_params_setting", {}),
                tts_type=application.get("tts_type", "BROWSER"),
                file_upload_enable=application.get("file_upload_enable", False),
                file_upload_setting=application.get("file_upload_setting", {}),
                work_flow={},
                mcp_enable=application.get("mcp_enable", False),
                mcp_tool_ids=application.get("mcp_tool_ids", []),
                mcp_servers=application.get("mcp_servers", {}),
                mcp_source=application.get("mcp_source", "referencing"),
                tool_enable=application.get("tool_enable", False),
                tool_ids=application.get("tool_ids", []),
                mcp_output_enable=application.get("mcp_output_enable", False),
            )


class ApplicationQueryRequest(serializers.Serializer):
    folder_id = serializers.CharField(required=False, label=_("folder id"))
    name = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Application Name"))
    desc = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Application Description"))
    publish_status = serializers.ChoiceField(
        required=False,
        label=_("Publish status"),
        choices=[("published", _("Published")), ("unpublished", _("Unpublished"))],
    )
    status = serializers.ChoiceField(
        required=False,
        label=_("Publish status"),
        choices=[
            ("published", _("Published")),
            ("unpublished", _("Unpublished")),
            ("on_portal", _("On portal")),
        ],
    )
    type = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Application type"))
    user_id = serializers.UUIDField(required=False, label=_("User ID"))
    create_user = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("create user"))


class ApplicationListResponse(serializers.Serializer):
    id = serializers.CharField(required=True, label=_("Primary key id"), help_text=_("Primary key id"))
    name = serializers.CharField(required=True, label=_("Application Name"), help_text=_("Application Name"))
    desc = serializers.CharField(
        required=True, label=_("Application Description"), help_text=_("Application Description")
    )
    is_publish = serializers.BooleanField(required=True, label=_("Model id"), help_text=_("Model id"))
    is_portal = serializers.BooleanField(
        required=True, label=_("Whether to publish on portal"), help_text=_("Whether to publish on portal")
    )
    category_ids = serializers.ListField(
        child=serializers.CharField(), required=True, label=_("Portal category IDs"), help_text=_("Portal category IDs")
    )
    type = serializers.CharField(required=True, label=_("Application type"), help_text=_("Application type"))
    resource_type = serializers.CharField(required=True, label=_("Resource type"), help_text=_("Resource type"))
    user_id = serializers.CharField(required=True, label=_("Affiliation user"), help_text=_("Affiliation user"))
    create_time = serializers.CharField(required=True, label=_("Creation time"), help_text=_("Creation time"))
    update_time = serializers.CharField(required=True, label=_("Modification time"), help_text=_("Modification time"))


class Query(serializers.Serializer):
    workspace_id = serializers.CharField(required=False, label=_("Workspace ID"))
    user_id = serializers.UUIDField(required=True, label=_("User ID"))

    def get_query_set(self, instance: Dict, workspace_manage: bool, is_x_pack_ee: bool):
        folder_query_set = QuerySet(ApplicationFolder)
        application_query_set = QuerySet(Application)
        workspace_id = self.data.get("workspace_id")
        user_id = self.data.get("user_id")
        desc = instance.get("desc")
        name = instance.get("name")
        publish_status = instance.get("publish_status")
        create_user = instance.get("create_user")
        if publish_status is not None:
            is_publish = True if publish_status == "published" else False
            application_query_set = application_query_set.filter(is_publish=is_publish)
        status = instance.get("status")
        if status is not None:
            if status == "unpublished":
                application_query_set = application_query_set.filter(is_publish=False)
            elif status == "published":
                application_query_set = application_query_set.filter(is_publish=True)
            elif status == "on_portal":
                application_query_set = application_query_set.filter(is_portal=True)
        if workspace_id is not None:
            folder_query_set = folder_query_set.filter(workspace_id=workspace_id)
            application_query_set = application_query_set.filter(workspace_id=workspace_id)
        folder_id = instance.get("folder_id")
        if folder_id is not None and folder_id != workspace_id:
            folder_query_set = folder_query_set.filter(parent=folder_id)
            application_query_set = application_query_set.filter(folder_id=folder_id)
        if name is not None:
            folder_query_set = folder_query_set.filter(name__contains=name)
            application_query_set = application_query_set.filter(name__contains=name)
        if desc is not None:
            folder_query_set = folder_query_set.filter(desc__contains=desc)
            application_query_set = application_query_set.filter(desc__contains=desc)
        if create_user is not None:
            application_query_set = application_query_set.filter(user_id=create_user)
        application_type = instance.get("type")
        if application_type:
            application_query_set = application_query_set.filter(type=application_type)
        application_custom_sql_query_set = application_query_set
        application_query_set = application_query_set.order_by("-create_time")

        resource_and_folder_query_set = QuerySet(WorkspaceUserResourcePermission).filter(
            auth_target_type="APPLICATION", workspace_id=workspace_id, user_id=user_id
        )
        resource_and_group_query_set = self.get_workspace_user_group_resource_permission_query_set(
            workspace_id, user_id
        )

        return (
            {
                "application_query_set": application_query_set,
                "workspace_user_resource_permission_query_set": resource_and_folder_query_set,
                "workspace_user_group_resource_permission_query_set": resource_and_group_query_set,
            }
            if (not workspace_manage)
            else {
                "application_query_set": application_query_set,
                "application_custom_sql": application_custom_sql_query_set,
            }
        )

    @staticmethod
    def is_x_pack_ee():
        workspace_user_role_mapping_model = DatabaseModelManage.get_model("workspace_user_role_mapping")
        role_permission_mapping_model = DatabaseModelManage.get_model("role_permission_mapping_model")
        return workspace_user_role_mapping_model is not None and role_permission_mapping_model is not None

    @staticmethod
    def get_workspace_user_group_resource_permission_query_set(workspace_id, user_id):
        return QuerySet(WorkspaceUserGroupResourcePermission).filter(
            auth_target_type="APPLICATION",
            workspace_id=workspace_id,
            user_group__user_relations__user_id=user_id,
        )

    def list(self, instance: Dict):
        self.is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        user_id = self.data.get("user_id")
        req_dict = ApplicationQueryRequest(data=instance)
        req_dict.is_valid(raise_exception=True)
        workspace_manage = is_workspace_manage_permission_read(user_id, workspace_id, "APPLICATION:READ")
        is_x_pack_ee = self.is_x_pack_ee()
        applications = native_search(
            self.get_query_set(req_dict.data, workspace_manage, is_x_pack_ee),
            select_string=get_file_content(
                os.path.join(
                    PROJECT_DIR,
                    "apps",
                    "application",
                    "sql",
                    "list_application.sql"
                    if workspace_manage
                    else ("list_application_user_ee.sql" if is_x_pack_ee else "list_application_user.sql"),
                )
            ),
        )
        return append_category_ids(applications)

    def page(self, current_page: int, page_size: int, instance: Dict):
        self.is_valid(raise_exception=True)
        req_dict = ApplicationQueryRequest(data=instance)
        req_dict.is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        user_id = self.data.get("user_id")
        workspace_manage = is_workspace_manage_permission_read(user_id, workspace_id, "APPLICATION:READ")
        is_x_pack_ee = self.is_x_pack_ee()
        result = native_page_search(
            current_page,
            page_size,
            self.get_query_set(req_dict.data, workspace_manage, is_x_pack_ee),
            get_file_content(
                os.path.join(
                    PROJECT_DIR,
                    "apps",
                    "application",
                    "sql",
                    "list_application.sql"
                    if workspace_manage
                    else ("list_application_user_ee.sql" if is_x_pack_ee else "list_application_user.sql"),
                )
            ),
        )

        append_category_ids(result["records"])
        return ResourceMappingSerializer().get_resource_count(result)


class ApplicationImportRequest(serializers.Serializer):
    file = UploadedFileField(required=True, label=_("file"))
    folder_id = serializers.CharField(required=True, label=_("Folder ID"))


class ApplicationEditSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, max_length=64, min_length=1, label=_("Application Name"))
    desc = serializers.CharField(
        required=False,
        max_length=256,
        min_length=1,
        allow_null=True,
        allow_blank=True,
        label=_("Application Description"),
    )
    model_id = serializers.CharField(required=False, allow_blank=True, allow_null=True, label=_("Model"))
    dialogue_number = serializers.IntegerField(
        required=False, min_value=0, max_value=1024, label=_("Historical chat records")
    )
    prologue = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=102400, label=_("Opening remarks")
    )
    knowledge_id_list = serializers.ListSerializer(
        required=False, child=serializers.UUIDField(required=True), label=_("Related Knowledge Base")
    )
    # 技能区关联的知识库，由模型按需检索
    skill_knowledge_ids = serializers.ListSerializer(
        required=False, child=serializers.UUIDField(required=True), label=_("Related Knowledge Base")
    )
    # 数据集相关设置
    knowledge_setting = KnowledgeSettingSerializer(required=False, allow_null=True, label=_("Dataset settings"))

    default_model_setting = serializers.DictField(required=False, label=_("Default model setting"))

    # 模型相关设置
    model_setting = ModelSettingSerializer(required=False, allow_null=True, label=_("Model setup"))
    # 问题补全
    problem_optimization = serializers.BooleanField(required=False, allow_null=True, label=_("Question completion"))
    icon = serializers.CharField(required=False, allow_null=True, label=_("Icon"))

    model_params_setting = serializers.DictField(required=False, label=_("Model parameters"))

    tts_model_enable = serializers.BooleanField(required=False, label=_("Voice playback enabled"))

    tts_model_id = serializers.UUIDField(required=False, allow_null=True, label=_("Voice playback model ID"))

    tts_type = serializers.CharField(required=False, label=_("Voice playback type"))

    tts_autoplay = serializers.BooleanField(required=False, label=_("Voice playback autoplay"))

    stt_model_enable = serializers.BooleanField(required=False, label=_("Voice recognition enabled"))

    stt_model_id = serializers.UUIDField(required=False, allow_null=True, label=_("Speech recognition model ID"))

    stt_autosend = serializers.BooleanField(required=False, label=_("Voice recognition automatic transmission"))


class ApplicationSerializer(serializers.Serializer):
    workspace_id = serializers.CharField(required=True, label=_("workspace id"))
    user_id = serializers.UUIDField(required=True, label=_("User ID"))

    @transaction.atomic
    def insert(self, instance: Dict):
        work_flow_template = instance.get("work_flow_template")
        application_type = instance.get("type")

        # 处理工作流模板安装逻辑
        if work_flow_template:
            return self.insert_template_workflow(instance)
        if "WORK_FLOW" == application_type:
            r = self.insert_workflow(instance)
        else:
            r = self.insert_simple(instance)
        UserResourcePermissionSerializer(
            data={
                "workspace_id": self.data.get("workspace_id"),
                "user_id": self.data.get("user_id"),
                "auth_target_type": AuthTargetType.APPLICATION.value,
            }
        ).auth_resource(str(r.get("id")))
        return r

    def insert_template_workflow(self, instance: Dict):
        self.is_valid(raise_exception=True)
        work_flow_template = instance.get("work_flow_template")
        download_url = work_flow_template.get("downloadUrl")
        if not validate_trusted_url(download_url, ALLOWED_DOWNLOAD_HOSTS):
            raise AppApiException(500, _("Illegal download url"))
        # 查找匹配的版本名称
        res = requests.get(download_url, timeout=5, allow_redirects=False)
        app = ApplicationSerializer(
            data={"user_id": self.data.get("user_id"), "workspace_id": self.data.get("workspace_id")}
        ).import_(
            {
                "file": bytes_to_uploaded_file(res.content, "file.mk"),
                "folder_id": instance.get("folder_id", instance.get("workspace_id")),
            },
            True,
        )
        work_flow = app.get("work_flow")
        for node in work_flow.get("nodes", []):
            if node.get("type") == "base-node":
                node_data = node.get("properties").get("node_data")
                node_data["name"] = instance.get("name")
                node_data["desc"] = instance.get("desc")
        QuerySet(Application).filter(id=app.get("id")).update(
            name=instance.get("name"), desc=instance.get("desc"), work_flow=work_flow
        )
        try:
            download_callback_url = work_flow_template.get("downloadCallbackUrl", "")
            if not validate_trusted_url(download_callback_url, ALLOWED_CALLBACK_HOSTS):
                raise AppApiException(500, _("Illegal download callback url"))
            requests.get(download_callback_url, timeout=5, allow_redirects=False)
        except Exception as e:
            maxkb_logger.error(f"callback appstore tool download error: {e}")
        return app

    def insert_workflow(self, instance: Dict):
        self.is_valid(raise_exception=True)
        user_id = self.data.get("user_id")
        workspace_id = self.data.get("workspace_id")
        wq = ApplicationCreateSerializer.WorkflowRequest(data=instance)
        wq.is_valid(raise_exception=True)
        validate_bound_tool_permissions(user_id, workspace_id, instance)
        application_model = wq.to_application_model(user_id, workspace_id, instance)
        validate_application_models(application_model)
        application_model.save()
        # 插入认证信息
        ApplicationAccessToken(
            application_id=application_model.id, access_token=hashlib.md5(str(uuid.uuid7()).encode()).hexdigest()[8:24]
        ).save()
        return ApplicationCreateSerializer.ApplicationResponse(application_model).data

    @staticmethod
    def to_application_knowledge_mapping(application_id: str, knowledge_id: str):
        return ResourceMapping(
            id=uuid.uuid7(),
            source_id=application_id,
            target_id=knowledge_id,
            source_type="APPLICATION",
            target_type="KNOWLEDGE",
        )

    def insert_simple(self, instance: Dict):
        self.is_valid(raise_exception=True)
        user_id = self.data.get("user_id")
        workspace_id = self.data.get("workspace_id")
        ApplicationCreateSerializer.SimplateRequest(data=instance).is_valid(user_id=user_id, raise_exception=True)
        validate_bound_tool_permissions(
            user_id, workspace_id, {field: instance.get(field) for field in SKILL_BINDING_FIELDS}
        )
        application_model = ApplicationCreateSerializer.SimplateRequest.to_application_model(
            user_id, workspace_id, instance
        )
        knowledge_id_list = instance.get("knowledge_id_list") or []
        application_model.knowledge_ids = [str(knowledge_id) for knowledge_id in knowledge_id_list]
        application_knowledge_mapping_model_list = [
            self.to_application_knowledge_mapping(application_model.id, knowledge_id)
            for knowledge_id in knowledge_id_list
        ]
        # 插入应用
        validate_application_models(application_model)
        application_model.save()
        # 插入认证信息
        ApplicationAccessToken(
            application_id=application_model.id, access_token=hashlib.md5(str(uuid.uuid7()).encode()).hexdigest()[8:24]
        ).save()
        # 插入关联数据
        QuerySet(ResourceMapping).bulk_create(application_knowledge_mapping_model_list)
        return ApplicationCreateSerializer.ApplicationResponse(application_model).data

    @transaction.atomic
    def import_(self, instance: dict, is_import_tool, with_valid=True):
        if with_valid:
            self.is_valid()
            ApplicationImportRequest(data=instance).is_valid(raise_exception=True)
        user_id = self.data.get("user_id")
        workspace_id = self.data.get("workspace_id")
        folder_id = instance.get("folder_id")
        mk_instance_bytes = instance.get("file").read()
        try:
            mk_instance = restricted_loads(mk_instance_bytes)
        except Exception:
            raise AppApiException(1001, _("Unsupported file format"))
        application = mk_instance.application
        tool_list = mk_instance.get_tool_list()
        update_tool_map = {}
        if len(tool_list) > 0:
            tool_id_list = reduce(
                lambda x, y: [*x, *y],
                [[tool.get("id"), generate_uuid((tool.get("id") + workspace_id or ""))] for tool in tool_list],
                [],
            )
            # 存在的工具列表
            exits_tool_id_list = [
                str(tool.id) for tool in QuerySet(Tool).filter(id__in=tool_id_list, workspace_id=workspace_id)
            ]
            # 需要更新的工具集合
            update_tool_map = {
                tool.get("id"): generate_uuid((tool.get("id") + workspace_id or ""))
                for tool in tool_list
                if not exits_tool_id_list.__contains__(tool.get("id"))
            }

            tool_list = [
                {**tool, "id": update_tool_map.get(tool.get("id"))}
                for tool in tool_list
                if not exits_tool_id_list.__contains__(tool.get("id"))
                and not exits_tool_id_list.__contains__(generate_uuid((tool.get("id") + workspace_id or "")))
            ]
        # 导入包内新建的工具由导入者本人持有,无需校验;仅需校验绑定到已存在工具的引用
        existing_bound_tool_ids = [
            tool_id for tool_id in get_bound_tool_ids(application) if tool_id not in update_tool_map
        ]
        if existing_bound_tool_ids:
            authorized_tool_ids = set(get_authorized_tool_ids(user_id, workspace_id, existing_bound_tool_ids))
            unauthorized_tool_ids = [
                tool_id for tool_id in existing_bound_tool_ids if tool_id not in authorized_tool_ids
            ]
            if unauthorized_tool_ids:
                message = lazy_format(
                    _("No permission to use tool(s): {tool_ids}"), tool_ids=", ".join(unauthorized_tool_ids)
                )
                raise AppApiException(403, str(message))
        self.reset_workflow(application.get("work_flow"), update_tool_map)
        validate_application_bindings(user_id, workspace_id, application)
        application_model = self.to_application(application, workspace_id, user_id, update_tool_map, folder_id)
        tool_model_list = [self.to_tool(f, workspace_id, user_id) for f in tool_list]
        clear_unavailable_workflow_models(application_model.work_flow, workspace_id)
        application_model.save()
        # 插入授权数据
        UserResourcePermissionSerializer(
            data={
                "workspace_id": self.data.get("workspace_id"),
                "user_id": self.data.get("user_id"),
                "auth_target_type": AuthTargetType.APPLICATION.value,
            }
        ).auth_resource(str(application_model.id))
        # 插入认证信息
        ApplicationAccessToken(
            application_id=application_model.id, access_token=hashlib.md5(str(uuid.uuid7()).encode()).hexdigest()[8:24]
        ).save()
        if is_import_tool:
            if len(tool_model_list) > 0:
                QuerySet(Tool).bulk_create(tool_model_list)
                QuerySet(ToolWorkflow).bulk_create(
                    [
                        ToolWorkflow(
                            workspace_id=workspace_id,
                            work_flow=self.reset_workflow(tool.get("work_flow"), update_tool_map),
                            tool_id=tool.get("id"),
                        )
                        for tool in tool_list
                        if tool.get("tool_type") == ToolType.WORKFLOW
                    ]
                )
                UserResourcePermissionSerializer(
                    data={
                        "workspace_id": self.data.get("workspace_id"),
                        "user_id": self.data.get("user_id"),
                        "auth_target_type": AuthTargetType.TOOL.value,
                    }
                ).auth_resource_batch([t.id for t in tool_model_list])

        return ApplicationCreateSerializer.ApplicationResponse(application_model).data

    @staticmethod
    def to_tool(tool, workspace_id, user_id):
        """
        @param workspace_id:
        @param user_id: 用户id
        @param tool: 工具
        @return:
        """
        # 如果是技能类型的工具，需要将code保存为文件
        code = tool.get("code")
        if tool.get("tool_type") == ToolType.SKILL:
            skill_file_id = uuid.uuid7()
            skill_file = File(
                id=skill_file_id,
                file_name=f"{tool.get('name')}.zip",
                source_type=FileSourceType.TOOL,
                source_id=tool.get("id"),
                meta={"skill_file": True},
            )
            skill_file.save(base64.b64decode(code))
            tool["code"] = skill_file_id
        return Tool(
            id=tool.get("id"),
            user_id=user_id,
            name=tool.get("name"),
            code=tool.get("code"),
            template_id=tool.get("template_id"),
            input_field_list=tool.get("input_field_list"),
            init_field_list=tool.get("init_field_list"),
            is_active=False if len((tool.get("init_field_list") or [])) > 0 else tool.get("is_active"),
            tool_type=tool.get("tool_type", "CUSTOM") or "CUSTOM",
            scope=ToolScope.WORKSPACE,
            folder_id=workspace_id,
            workspace_id=workspace_id,
        )

    @staticmethod
    def reset_workflow(work_flow, update_tool_map):
        for node, _node_data in _workflow_nodes(work_flow):
            hand_node(node, update_tool_map)
        return work_flow

    @staticmethod
    def to_application(application, workspace_id, user_id, update_tool_map, folder_id):
        work_flow = application.get("work_flow")
        # v2 导出的应用不经过数据库迁移，导入时转换显隐条件
        normalize_workflow_visibility(work_flow)
        return Application(
            id=uuid.uuid7(),
            user_id=user_id,
            name=application.get("name"),
            workspace_id=workspace_id,
            folder_id=folder_id,
            desc=application.get("desc"),
            prologue=application.get("prologue"),
            dialogue_number=application.get("dialogue_number"),
            knowledge_setting=application.get("knowledge_setting"),
            model_setting=application.get("model_setting"),
            model_params_setting=application.get("model_params_setting"),
            tts_model_params_setting=application.get("tts_model_params_setting"),
            problem_optimization=application.get("problem_optimization"),
            icon="./favicon.ico",
            work_flow=work_flow,
            type=application.get("type"),
            problem_optimization_prompt=application.get("problem_optimization_prompt"),
            tts_model_enable=application.get("tts_model_enable"),
            stt_model_enable=application.get("stt_model_enable"),
            tts_type=application.get("tts_type"),
            clean_time=application.get("clean_time"),
            file_clean_time=application.get("file_clean_time") or 180,
            file_upload_enable=application.get("file_upload_enable"),
            file_upload_setting=application.get("file_upload_setting"),
            long_term_enable=application.get("long_term_enable") or False,
            long_term_model_params_setting=application.get("long_term_model_params_setting") or {},
            long_term_trigger_type=application.get("long_term_trigger_type") or "ROUND",
            long_term_trigger_setting=application.get("long_term_trigger_setting") or {},
            tool_ids=[update_tool_map.get(tool_id, tool_id) for tool_id in application.get("tool_ids", [])],
            skill_tool_ids=[update_tool_map.get(tool_id, tool_id) for tool_id in application.get("skill_tool_ids", [])],
            mcp_tool_ids=[update_tool_map.get(tool_id, tool_id) for tool_id in application.get("mcp_tool_ids", [])],
        )

    class StoreApplication(serializers.Serializer):
        user_id = serializers.UUIDField(required=True, label=_("User ID"))
        name = serializers.CharField(required=False, label=_("tool name"), allow_null=True, allow_blank=True)

        def get_appstore_templates(self):
            self.is_valid(raise_exception=True)
            # 下载zip文件
            try:
                appstore_url = CONFIG.get("APPSTORE_URL", "https://apps-assets.fit2cloud.com/stable/maxkb.json.zip")
                res = requests.get(appstore_url, timeout=5)
                res.raise_for_status()
                # 创建临时文件保存zip
                with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as temp_zip:
                    temp_zip.write(res.content)
                    temp_zip_path = temp_zip.name

                try:
                    # 解压zip文件
                    with zipfile.ZipFile(temp_zip_path, "r") as zip_ref:
                        # 获取zip中的第一个文件（假设只有一个json文件）
                        json_filename = zip_ref.namelist()[0]
                        json_content = zip_ref.read(json_filename)

                    # 将json转换为字典
                    tool_store = json.loads(json_content.decode("utf-8"))
                    tag_dict = {tag["name"]: tag["key"] for tag in tool_store["additionalProperties"]["tags"]}
                    filter_apps = []
                    for tool in tool_store["apps"]:
                        if self.data.get("name", "") != "":
                            if self.data.get("name").lower() not in tool.get("name", "").lower():
                                continue
                        if not tool["downloadUrl"].endswith(".mk"):
                            continue
                        versions = tool.get("versions", [])
                        tool["label"] = tag_dict[tool.get("tags")[0]] if tool.get("tags") else ""
                        tool["version"] = next(
                            (
                                version.get("name")
                                for version in versions
                                if version.get("downloadUrl") == tool["downloadUrl"]
                            ),
                        )
                        filter_apps.append(tool)

                    tool_store["apps"] = filter_apps
                    return tool_store
                finally:
                    # 清理临时文件
                    os.unlink(temp_zip_path)
            except Exception as e:
                maxkb_logger.error(f"fetch appstore tools error: {e}")
                return {"apps": [], "additionalProperties": {"tags": []}}


class TextToSpeechRequest(serializers.Serializer):
    text = serializers.CharField(required=True, label=_("Text"))


class SpeechToTextRequest(serializers.Serializer):
    file = UploadedFileField(required=True, label=_("file"))


class PlayDemoTextRequest(serializers.Serializer):
    tts_model_id = serializers.UUIDField(required=True, label=_("Text to speech model ID"))


async def get_mcp_tools(servers):
    backend = SandboxMCPBackend(servers)
    return await backend.get_tools()


class McpServersSerializer(serializers.Serializer):
    mcp_servers = serializers.JSONField(required=True)


class ApplicationOperateSerializer(serializers.Serializer):
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))
    user_id = serializers.UUIDField(required=True, label=_("User ID"))
    workspace_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("Workspace ID"))
    publish_name = serializers.CharField(
        required=False, max_length=128, allow_null=True, allow_blank=True, label=_("Publish Name")
    )
    publish_desc = serializers.CharField(
        required=False, max_length=1024, allow_null=True, allow_blank=True, label=_("Publish Desc")
    )

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        query_set = QuerySet(Application).filter(id=self.data.get("application_id"))
        if workspace_id:
            query_set = query_set.filter(workspace_id=workspace_id)
        if not query_set.exists():
            raise AppApiException(500, _("Application id does not exist"))

    def get_mcp_servers(self, instance, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
            McpServersSerializer(data=instance).is_valid(raise_exception=True)
        servers = json.loads(instance.get("mcp_servers"))
        ToolExecutor().validate_mcp_transport(json.dumps(servers))
        tools = []
        for server in servers:
            tools += [
                {
                    "server": server,
                    "name": tool.name,
                    "description": tool.description,
                    "args_schema": tool.args_schema,
                }
                for tool in asyncio.run(get_mcp_tools({server: servers[server]}))
            ]
        return tools

    def delete(self, with_valid=True):
        from trigger.handler.simple_tools import deploy
        from trigger.serializers.trigger import TriggerModelSerializer

        if with_valid:
            self.is_valid()
        application_id = self.data.get("application_id")
        QuerySet(ApplicationVersion).filter(application_id=application_id).delete()
        QuerySet(ResourceMapping).filter(Q(target_id=application_id) | Q(source_id=application_id)).delete()
        QuerySet(WorkspaceUserResourcePermission).filter(target=application_id).delete()
        QuerySet(Application).filter(id=application_id).delete()
        trigger_ids = list(
            QuerySet(TriggerTask)
            .filter(source_type="APPLICATION", source_id=application_id)
            .values("trigger_id")
            .distinct()
        )
        QuerySet(TriggerTask).filter(source_type="APPLICATION", source_id=application_id).delete()
        for trigger_id in trigger_ids:
            trigger = Trigger.objects.filter(id=trigger_id["trigger_id"]).first()
            if trigger and trigger.is_active:
                deploy(TriggerModelSerializer(trigger).data, **{})
        #
        schedule_extract_long_term_memory(self.data.get("workspace_id"), application_id, False, None, None)
        return True

    def export(self, with_valid=True):
        try:
            if with_valid:
                self.is_valid()
            application_id = self.data.get("application_id")
            application = QuerySet(Application).filter(id=application_id).first()
            from common.utils.workflow_reference import get_exportable_tools

            bindings = (
                {"work_flow": application.work_flow}
                if application.type == ApplicationTypeChoices.WORK_FLOW
                else {
                    "tool_ids": application.tool_ids,
                    "mcp_tool_ids": application.mcp_tool_ids,
                    "skill_tool_ids": application.skill_tool_ids,
                }
            )
            tool_list = get_exportable_tools(bindings, application.workspace_id, self.data["user_id"])
            tw_dict = {
                tw.tool_id: tw
                for tw in QuerySet(ToolWorkflow).filter(
                    tool_id__in=[tool.id for tool in tool_list if tool.tool_type == ToolType.WORKFLOW]
                )
            }
            # 如果是技能工具，则需要将code字段转换为文件内容的base64字符串
            for tool in tool_list:
                if tool.tool_type == ToolType.SKILL:
                    skill_file = (
                        QuerySet(File)
                        .filter(id=tool.code, source_type=FileSourceType.TOOL, source_id=str(tool.id))
                        .first()
                    )
                    if skill_file:
                        tool.code = base64.b64encode(skill_file.get_bytes()).decode("utf-8")
            application_dict = ApplicationSerializerModel(application).data

            mk_instance = MKInstance(
                application_dict, [], "v2", [self.to_tool_dict(tool, tw_dict) for tool in tool_list]
            )
            application_pickle = pickle.dumps(mk_instance)
            response = HttpResponse(content_type="text/plain", content=application_pickle)
            response["Content-Disposition"] = f'attachment; filename="{application.name}.mk"'
            return response
        except Exception as e:
            return result.error(str(e), response_status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def export_skills(self, site_url, with_valid=True):
        if with_valid:
            self.is_valid()
        from application.serializers.application_skill import build_application_skill_zip, get_chat_base_url

        base_url = get_chat_base_url(site_url)
        application = QuerySet(Application).filter(id=self.data.get("application_id")).first()
        skill_name, content = build_application_skill_zip(application, base_url)
        response = HttpResponse(content_type="application/zip", content=content)
        response["Content-Disposition"] = f'attachment; filename="{skill_name}.zip"'
        return response

    @staticmethod
    def to_tool_dict(tool, tool_workflow_dict):
        if tool.tool_type == ToolType.WORKFLOW:
            return {**ToolExportModelSerializer(tool).data, "work_flow": tool_workflow_dict.get(tool.id).work_flow}
        return ToolExportModelSerializer(tool).data

    @staticmethod
    def reset_application_version(application_version, application):
        update_field_dict = {
            "application_name": "name",
            "desc": "desc",
            "prologue": "prologue",
            "dialogue_number": "dialogue_number",
            "user_id": "user_id",
            "model_id": "model_id",
            "knowledge_setting": "knowledge_setting",
            "model_setting": "model_setting",
            "model_params_setting": "model_params_setting",
            "tts_model_params_setting": "tts_model_params_setting",
            "stt_model_params_setting": "stt_model_params_setting",
            "problem_optimization": "problem_optimization",
            "icon": "icon",
            "work_flow": "work_flow",
            "problem_optimization_prompt": "problem_optimization_prompt",
            "tts_model_id": "tts_model_id",
            "stt_model_id": "stt_model_id",
            "tts_model_enable": "tts_model_enable",
            "stt_model_enable": "stt_model_enable",
            "tts_type": "tts_type",
            "tts_autoplay": "tts_autoplay",
            "stt_autosend": "stt_autosend",
            "file_upload_enable": "file_upload_enable",
            "file_upload_setting": "file_upload_setting",
            "mcp_enable": "mcp_enable",
            "mcp_tool_ids": "mcp_tool_ids",
            "mcp_servers": "mcp_servers",
            "mcp_source": "mcp_source",
            "tool_enable": "tool_enable",
            "tool_ids": "tool_ids",
            "application_enable": "application_enable",
            "application_ids": "application_ids",
            "skill_tool_ids": "skill_tool_ids",
            "knowledge_ids": "knowledge_ids",
            "skill_knowledge_ids": "skill_knowledge_ids",
            "mcp_output_enable": "mcp_output_enable",
            "long_term_enable": "long_term_enable",
            "long_term_model_id": "long_term_model_id",
            "long_term_model_params_setting": "long_term_model_params_setting",
            "long_term_trigger_type": "long_term_trigger_type",
            "long_term_trigger_setting": "long_term_trigger_setting",
            "type": "type",
            "default_model_setting": "default_model_setting",
        }

        for version_field, app_field in update_field_dict.items():
            _v = getattr(application, app_field)
            setattr(application_version, version_field, _v)

    @transaction.atomic
    def publish(self, instance, with_valid=True):
        if with_valid:
            self.is_valid()
        user_id = self.data.get("user_id")
        workspace_id = self.data.get("workspace_id")
        name = (instance or {}).get("publish_name")
        if not name or not str(name).strip():
            raise AppApiException(500, _("publish_name is required"))
        publish_desc = (instance or {}).get("publish_desc") or ""
        user = QuerySet(User).filter(id=user_id).first()
        application = (
            QuerySet(Application).filter(id=self.data.get("application_id"), workspace_id=workspace_id).first()
        )
        validate_application_models(application, stored_defaults=application.default_model_setting or {})
        _validate_child_bindings(
            user_id,
            workspace_id,
            _application_bindings({"work_flow": application.work_flow, "application_ids": application.application_ids}),
            _published_child_bindings(application),
        )
        if application.type == ApplicationTypeChoices.WORK_FLOW:
            work_flow = application.work_flow
            if work_flow is None:
                raise AppApiException(500, _("work_flow is a required field"))
            new_instance(work_flow).is_valid(workflow_type=WorkflowType.APPLICATION)
            base_node = get_base_node_work_flow(work_flow)
            if base_node is not None:
                node_data = base_node.get("properties").get("node_data")
                if node_data is not None:
                    application.name = node_data.get("name")
                    application.desc = node_data.get("desc")
                    application.prologue = node_data.get("prologue")
            application.work_flow = work_flow
        application.publish_time = timezone.now()
        application.is_publish = True
        # The draft owns its resource mappings; only the published snapshot needs
        # the normalized model bindings when publishing without an editor save.
        application.save(update_fields=["name", "desc", "prologue", "publish_time", "is_publish", "update_time"])
        work_flow_version = ApplicationVersion(
            work_flow=application.work_flow,
            application=application,
            name=name,
            publish_user_id=user_id,
            publish_user_name=user.username,
            publish_desc=publish_desc,
            workspace_id=workspace_id,
        )
        self.reset_application_version(work_flow_version, application)
        work_flow_version.save()
        access_token = hashlib.md5(str(uuid.uuid7()).encode()).hexdigest()[8:24]
        application_access_token = QuerySet(ApplicationAccessToken).filter(application_id=application.id).first()
        if application_access_token is None:
            application_access_token = ApplicationAccessToken(
                application_id=application.id, access_token=access_token, is_active=True
            )
            application_access_token.save()
        else:
            access_token = application_access_token.access_token
        del_application_access_token(access_token)
        QuerySet(TriggerTask).filter(source_type="APPLICATION", source_id=self.data.get("application_id")).update(
            is_active=True
        )
        return self.one(with_valid=False)

    def portal_up(self, instance=None, with_valid=True):
        """上架到门户：仅已发布的应用可上架，调用方需具备门户上架权限。"""
        if with_valid:
            self.is_valid()
        payload = ApplicationPortalUpSerializer(data=instance or {})
        payload.is_valid(raise_exception=True)
        portal_up(
            self.data.get("application_id"), self.data.get("workspace_id"), payload.validated_data.get("category_ids")
        )
        return self.one(with_valid=False)

    def portal_down(self, with_valid=True):
        """从门户下架并清空分类关联，调用方需具备门户下架权限。"""
        if with_valid:
            self.is_valid()
        portal_down(self.data.get("application_id"), self.data.get("workspace_id"))
        return self.one(with_valid=False)

    def edit_portal_category(self, instance: Dict, with_valid=True):
        """全量覆盖上架分类，返回保存后的分类。"""
        if with_valid:
            self.is_valid()
        payload = ApplicationPortalCategorySerializer(data=instance)
        payload.is_valid(raise_exception=True)
        category_ids = payload.validated_data["category_ids"]
        edit_portal_categories(self.data.get("application_id"), self.data.get("workspace_id"), category_ids)
        categories = sorted(
            validate_portal_categories(category_ids), key=lambda item: (item.sort_order, item.create_time, item.id)
        )
        return [{"id": str(category.id), "name": category.name} for category in categories]

    @staticmethod
    def update_work_flow_model(instance):
        if "nodes" not in instance.get("work_flow"):
            return
        nodes = instance.get("work_flow")["nodes"]
        for node in nodes:
            if node["id"] == "base-node":
                node_data = node["properties"]["node_data"]
                if "stt_model_id" in node_data:
                    instance["stt_model_id"] = node_data["stt_model_id"]
                if "tts_model_id" in node_data:
                    instance["tts_model_id"] = node_data["tts_model_id"]
                if "stt_model_enable" in node_data:
                    instance["stt_model_enable"] = node_data["stt_model_enable"]
                if "tts_model_enable" in node_data:
                    instance["tts_model_enable"] = node_data["tts_model_enable"]
                if "tts_type" in node_data:
                    instance["tts_type"] = node_data["tts_type"]
                if "tts_autoplay" in node_data:
                    instance["tts_autoplay"] = node_data["tts_autoplay"]
                if "stt_autosend" in node_data:
                    instance["stt_autosend"] = node_data["stt_autosend"]
                if "tts_model_params_setting" in node_data:
                    instance["tts_model_params_setting"] = node_data["tts_model_params_setting"]
                if "stt_model_params_setting" in node_data:
                    instance["stt_model_params_setting"] = node_data["stt_model_params_setting"]
                if "file_upload_enable" in node_data:
                    instance["file_upload_enable"] = node_data["file_upload_enable"]
                if "file_upload_setting" in node_data:
                    instance["file_upload_setting"] = node_data["file_upload_setting"]
                if "name" in node_data:
                    instance["name"] = node_data["name"]
                if "long_term_enable" in node_data:
                    instance["long_term_enable"] = node_data["long_term_enable"]
                if "long_term_model_id" in node_data:
                    instance["long_term_model_id"] = node_data["long_term_model_id"]
                if "long_term_model_params_setting" in node_data:
                    instance["long_term_model_params_setting"] = node_data["long_term_model_params_setting"]
                if "long_term_trigger_type" in node_data:
                    instance["long_term_trigger_type"] = node_data["long_term_trigger_type"]
                if "long_term_trigger_setting" in node_data:
                    instance["long_term_trigger_setting"] = node_data["long_term_trigger_setting"]
                break
        knowledge_node_list = ApplicationOperateSerializer.get_search_node(instance.get("work_flow"))
        for knowledge_node in knowledge_node_list:
            node_data = knowledge_node.get("properties").get("node_data")
            # 用户修改的知识库id
            knowledge_id_list = node_data.get("knowledge_id_list") or []
            no_permission_knowledge_id_list = node_data.get("no_permission_knowledge_id_list") or []
            node_data["knowledge_id_list"] = no_permission_knowledge_id_list + knowledge_id_list

    def move(self, folder_id: str):
        self.is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        folder_id = validate_move_folder(ApplicationFolder, workspace_id, folder_id)
        QuerySet(Application).filter(id=self.data.get("application_id"), workspace_id=workspace_id).update(
            folder_id=folder_id
        )
        return True

    @transaction.atomic
    def edit(self, instance: Dict, with_valid=True, *, check_bound_resource_permissions=True):
        if with_valid:
            self.is_valid()
            ApplicationEditSerializer(data=instance).is_valid(raise_exception=True)
        application_id = self.data.get("application_id")

        application = QuerySet(Application).get(id=application_id)
        validate_edit_folder(instance, application)
        if instance.keys() <= {"name", "desc", "icon", "prologue", "clean_time", "file_clean_time", "folder_id"}:
            changed = [key for key, value in instance.items() if key != "folder_id" and value is not None]
            for key in changed:
                setattr(application, key, instance[key])
            if changed:
                application.save(update_fields=[*changed, "update_time"])
            return self.one(with_valid=False)
        #  处理工作流模板逻辑
        if "work_flow_template" in instance:
            return self.update_template_workflow(instance, application)

        if check_bound_resource_permissions:
            validate_bound_tool_permissions(
                self.data.get("user_id"), self.data.get("workspace_id"), instance, stored_application=application
            )

        if "work_flow" in instance:
            # 把工作流中的字段提取到表上
            self.update_work_flow_model(instance)
        stored_defaults = application.default_model_setting or {}
        for field in APPLICATION_MODEL_FIELDS:
            if field in instance or "work_flow" in instance:
                setattr(application, field, instance.get(field) or None)
        if "mcp_servers" in instance and len(instance.get("mcp_servers", {})) > 0:
            ToolExecutor().validate_mcp_transport(json.dumps(instance.get("mcp_servers")))
        update_keys = [
            "name",
            "desc",
            "multiple_rounds_dialogue",
            "prologue",
            "status",
            "knowledge_setting",
            "model_setting",
            "problem_optimization",
            "dialogue_number",
            "tts_model_enable",
            "stt_model_enable",
            "tts_type",
            "tts_autoplay",
            "stt_autosend",
            "file_upload_enable",
            "file_upload_setting",
            "api_key_is_active",
            "icon",
            "work_flow",
            "model_params_setting",
            "tts_model_params_setting",
            "stt_model_params_setting",
            "mcp_enable",
            "mcp_tool_ids",
            "mcp_servers",
            "mcp_source",
            "tool_enable",
            "tool_ids",
            "mcp_output_enable",
            "application_enable",
            "application_ids",
            "skill_tool_ids",
            "long_term_enable",
            "long_term_model_params_setting",
            "long_term_trigger_setting",
            "long_term_trigger_type",
            "problem_optimization_prompt",
            "clean_time",
            "file_clean_time",
            "default_model_setting",
        ]
        for update_key in update_keys:
            if update_key in instance and instance.get(update_key) is not None:
                application.__setattr__(update_key, instance.get(update_key))
        validate_application_models(application, editing=True, stored_defaults=stored_defaults)
        # 当前用户可修改关联的知识库列表
        application_knowledge_id_list = [
            str(knowledge.get("id")) for knowledge in self.list_knowledge(with_valid=False)
        ]
        knowledge_id_list = instance.get("knowledge_id_list") or []
        self.validate_knowledge_ids(knowledge_id_list, application_knowledge_id_list)
        if application.type == ApplicationTypeChoices.SIMPLE:
            for request_key, field in (
                ("knowledge_id_list", "knowledge_ids"),
                ("skill_knowledge_ids", "skill_knowledge_ids"),
            ):
                if instance.get(request_key) is None:
                    continue
                self.validate_knowledge_ids(instance[request_key], application_knowledge_id_list)
                setattr(
                    application,
                    field,
                    self.merge_knowledge_ids(
                        getattr(application, field), instance[request_key], application_knowledge_id_list
                    ),
                )
            # 简易应用的知识库引用由 knowledge_ids 和 skill_knowledge_ids 生成
            knowledge_mapping = []
        else:
            knowledge_mapping = self.get_application_knowledge_mapping(
                application_knowledge_id_list, knowledge_id_list, application_id
            )
        application.save()
        update_resource_mapping_by_application(application_id, knowledge_mapping)
        schedule_extract_long_term_memory.delay(
            application.workspace_id,
            application_id,
            application.long_term_enable,
            application.long_term_trigger_type,
            application.long_term_trigger_setting,
        )
        return self.one(with_valid=False)

    def update_template_workflow(self, instance: Dict, app: Application):
        self.is_valid(raise_exception=True)
        work_flow_template = instance.get("work_flow_template")
        download_url = work_flow_template.get("downloadUrl")
        if not validate_trusted_url(download_url, ALLOWED_DOWNLOAD_HOSTS):
            raise AppApiException(500, _("Illegal download url"))
        # 查找匹配的版本名称
        res = requests.get(download_url, timeout=5, allow_redirects=False)
        try:
            mk_instance = restricted_loads(res.content)
        except Exception:
            raise AppApiException(1001, _("Unsupported file format"))
        application = mk_instance.application
        tool_list = mk_instance.get_tool_list()
        update_tool_map = {}
        if len(tool_list) > 0:
            tool_id_list = reduce(
                lambda x, y: [*x, *y],
                [[tool.get("id"), generate_uuid((tool.get("id") + app.workspace_id or ""))] for tool in tool_list],
                [],
            )
            # 存在的工具列表
            exits_tool_id_list = [
                str(tool.id) for tool in QuerySet(Tool).filter(id__in=tool_id_list, workspace_id=app.workspace_id)
            ]
            # 需要更新的工具集合
            update_tool_map = {
                tool.get("id"): generate_uuid((tool.get("id") + app.workspace_id or ""))
                for tool in tool_list
                if not exits_tool_id_list.__contains__(tool.get("id"))
            }

            tool_list = [
                {**tool, "id": update_tool_map.get(tool.get("id"))}
                for tool in tool_list
                if not exits_tool_id_list.__contains__(tool.get("id"))
                and not exits_tool_id_list.__contains__(generate_uuid((tool.get("id") + app.workspace_id or "")))
            ]

        tool_model_list = [self.to_tool(f, app.workspace_id, self.data.get("user_id")) for f in tool_list]
        work_flow = ApplicationSerializer.reset_workflow(application.get("work_flow"), update_tool_map)
        validate_application_bindings(self.data.get("user_id"), app.workspace_id, {"work_flow": work_flow})
        clear_unavailable_workflow_models(work_flow, app.workspace_id)
        app.work_flow = work_flow
        application = mk_instance.application
        app.name = application.get("name")
        app.desc = application.get("desc")
        app.save()

        if len(tool_model_list) > 0:
            QuerySet(Tool).bulk_create(tool_model_list)
            UserResourcePermissionSerializer(
                data={
                    "workspace_id": app.workspace_id,
                    "user_id": self.data.get("user_id"),
                    "auth_target_type": AuthTargetType.TOOL.value,
                }
            ).auth_resource_batch([t.id for t in tool_model_list])
        try:
            download_callback_url = work_flow_template.get("downloadCallbackUrl", "")
            if not validate_trusted_url(download_callback_url, ALLOWED_CALLBACK_HOSTS):
                raise AppApiException(500, _("Illegal download callback url"))
            requests.get(download_callback_url, timeout=5, allow_redirects=False)
        except Exception as e:
            maxkb_logger.error(f"callback appstore tool download error: {e}")

        return self.one(with_valid=False)

    @staticmethod
    def to_tool(tool, workspace_id, user_id):
        return Tool(
            id=tool.get("id"),
            user_id=user_id,
            name=tool.get("name"),
            code=tool.get("code"),
            template_id=tool.get("template_id"),
            input_field_list=tool.get("input_field_list"),
            init_field_list=tool.get("init_field_list"),
            is_active=False if len((tool.get("init_field_list") or [])) > 0 else tool.get("is_active"),
            scope=ToolScope.WORKSPACE,
            folder_id=workspace_id,
            workspace_id=workspace_id,
        )

    def one(self, with_valid=True):
        if with_valid:
            self.is_valid()
        application_id = self.data.get("application_id")
        application = QuerySet(Application).get(id=application_id)
        available_knowledge_list = self.list_knowledge(with_valid=False)
        available_knowledge_dict = {knowledge.get("id"): knowledge for knowledge in available_knowledge_list}
        knowledge_list = []
        knowledge_id_list = []
        skill_knowledge_list = []
        if application.type == "SIMPLE":
            knowledge_list = [
                available_knowledge_dict[knowledge_id]
                for knowledge_id in application.knowledge_ids
                if knowledge_id in available_knowledge_dict
            ]
            knowledge_id_list = [k.get("id") for k in knowledge_list]
            skill_knowledge_list = [
                {key: available_knowledge_dict[knowledge_id].get(key) for key in SKILL_KNOWLEDGE_FIELDS}
                for knowledge_id in application.skill_knowledge_ids
                if knowledge_id in available_knowledge_dict
            ]
        else:
            clear_unavailable_workflow_models(
                application.work_flow, application.workspace_id, application.default_model_setting
            )
            clear_unavailable_ai_chat_tools(application.work_flow, application.workspace_id)
            self.update_knowledge_node(application.work_flow, available_knowledge_dict)
            update_form_knowledge_fields(application.work_flow)

        # 字段包含当前用户无权查看的知识库，只返回可见部分
        application_dict = ApplicationSerializerModel(application).data
        application_dict.pop("knowledge_ids")
        return {
            **application_dict,
            "knowledge_id_list": knowledge_id_list,
            "knowledge_list": knowledge_list,
            "skill_knowledge_ids": [knowledge["id"] for knowledge in skill_knowledge_list],
            "skill_knowledge_list": skill_knowledge_list,
            "category_ids": get_application_category_ids([application_id])[str(application_id)],
        }

    @staticmethod
    def get_search_node(work_flow):
        if work_flow is None:
            return []
        response = []
        if "nodes" in work_flow:
            for node in work_flow.get("nodes"):
                if node.get("type", "") == "search-knowledge-node":
                    response.append(node)
                if node.get("type") == "loop-node":
                    r = ApplicationOperateSerializer.get_search_node(
                        node.get("properties", {}).get("node_data", {}).get("loop_body")
                    )
                    for rn in r:
                        response.append(rn)
        return response

    def update_knowledge_node(self, workflow, available_knowledge_dict):
        """
        修改知识库检索节点 数据
        定义 all_knowledge_id_list:    所有的关联知识库
            knowledge_id_list:          当前用户可看到的关联知识库列表
            knowledge_list:           用户
        @param workflow:              知识库
        @param available_knowledge_dict:   当前用户可用的知识库
        @return:
        """
        knowledge_node_list = self.get_search_node(workflow)
        for search_node in knowledge_node_list:
            node_data = search_node.get("properties", {}).get("node_data", {})
            # 当前知识库关联的所有知识库
            knowledge_id_list = node_data.get("knowledge_id_list", [])
            knowledge_list = [
                available_knowledge_dict.get(knowledge_id)
                for knowledge_id in knowledge_id_list
                if available_knowledge_dict.__contains__(knowledge_id)
            ]
            node_data["all_knowledge_id_list"] = knowledge_id_list
            node_data["no_permission_knowledge_id_list"] = [
                knowledge_id
                for knowledge_id in knowledge_id_list
                if not available_knowledge_dict.__contains__(knowledge_id)
            ]
            node_data["knowledge_id_list"] = [knowledge.get("id") for knowledge in knowledge_list]
            node_data["knowledge_list"] = knowledge_list

    def list_knowledge(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")
        user_id = self.data.get("user_id")
        knowledge_workspace_authorization_model = DatabaseModelManage.get_model("knowledge_workspace_authorization")
        share_knowledge_list = []
        if knowledge_workspace_authorization_model is not None:
            white_list_condition = Q(authentication_type="WHITE_LIST") & Q(workspace_id_list__contains=[workspace_id])
            default_condition = ~Q(authentication_type="WHITE_LIST") & ~Q(workspace_id_list__contains=[workspace_id])
            # 组合查询
            query = white_list_condition | default_condition
            inner = QuerySet(knowledge_workspace_authorization_model).filter(query)
            share_knowledge_list = [
                {**KnowledgeModelSerializer(k).data, "scope": "SHARED"}
                for k in QuerySet(Knowledge).filter(id__in=inner)
            ]
        workspace_knowledge_list = [
            {**k, "scope": "WORKSPACE"}
            for k in KnowledgeSerializer.Query(
                data={"workspace_id": workspace_id, "scope": KnowledgeScope.WORKSPACE, "user_id": user_id}
            ).list()
            if k.get("resource_type") == "knowledge"
        ]

        return [*workspace_knowledge_list, *share_knowledge_list]

    @staticmethod
    def save_application_knowledge_mapping(application_knowledge_id_list, knowledge_id_list, application_id):
        # 需要排除已删除的数据集
        knowledge_id_list = [knowledge.id for knowledge in QuerySet(Knowledge).filter(id__in=knowledge_id_list)]

        # 删除已经关联的id
        QuerySet(ResourceMapping).filter(
            target_id__in=application_knowledge_id_list,
            source_id=application_id,
            source_type="APPLICATION",
            target_type="KNOWLEDGE",
        ).delete()
        # 插入
        QuerySet(ResourceMapping).bulk_create(
            [
                ResourceMapping(
                    source_id=application_id, target_id=knowledge_id, source_type="APPLICATION", target_type="KNOWLEDGE"
                )
                for knowledge_id in knowledge_id_list
            ]
        ) if len(knowledge_id_list) > 0 else None

    @staticmethod
    def validate_knowledge_ids(knowledge_ids, available_ids):
        for knowledge_id in knowledge_ids:
            if str(knowledge_id) not in available_ids:
                message = lazy_format(
                    _("Unknown knowledge base id {dataset_id}, unable to associate"), dataset_id=knowledge_id
                )
                raise AppApiException(500, str(message))

    @staticmethod
    def merge_knowledge_ids(current_ids, selected_ids, available_ids):
        """用提交的知识库替换当前用户可见的部分，保留其不可见且仍存在的关联。"""
        hidden_ids = [knowledge_id for knowledge_id in current_ids if knowledge_id not in available_ids]
        existing_ids = {str(pk) for pk in QuerySet(Knowledge).filter(id__in=hidden_ids).values_list("id", flat=True)}
        retained_ids = [knowledge_id for knowledge_id in hidden_ids if knowledge_id in existing_ids]
        return list(dict.fromkeys([*retained_ids, *map(str, selected_ids)]))

    @staticmethod
    def get_application_knowledge_mapping(application_knowledge_id_list, knowledge_id_list, application_id):
        """

        @param application_knowledge_id_list:  当前应用可修改的知识库列表
        @param knowledge_id_list:              用户修改的知识库列表
        @param application_id:                 应用id
        @return:
        """
        # 当前知识库和应用已关联列表
        knowledge_application_mapping_list = (
            QuerySet(ResourceMapping)
            .filter(
                source_id=application_id,
                source_type="APPLICATION",
                target_type="KNOWLEDGE",
            )
            .exclude(target_id__in=application_knowledge_id_list)
        )
        edit_knowledge_list = [
            ResourceMapping(
                source_id=application_id, target_id=knowledge_id, source_type="APPLICATION", target_type="KNOWLEDGE"
            )
            for knowledge_id in knowledge_id_list
        ]
        return list(knowledge_application_mapping_list) + edit_knowledge_list

    def speech_to_text(self, instance, debug=True, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
            SpeechToTextRequest(data=instance).is_valid(raise_exception=True)
        application_id = self.data.get("application_id")
        if debug:
            application = QuerySet(Application).filter(id=application_id).first()
        else:
            application = (
                QuerySet(ApplicationVersion).filter(application_id=application_id).order_by("-create_time").first()
            )
        if application.stt_model_enable:
            model = get_speech_model(
                application.stt_model_id, application.workspace_id, "stt_model_id", application.stt_model_params_setting
            )
            text = model.speech_to_text(instance.get("file"))
            return text

    def text_to_speech(self, instance, debug=True, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
            TextToSpeechRequest(data=instance).is_valid(raise_exception=True)
        application_id = self.data.get("application_id")
        if debug:
            application = QuerySet(Application).filter(id=application_id).first()
        else:
            application = (
                QuerySet(ApplicationVersion).filter(application_id=application_id).order_by("-create_time").first()
            )
        if application.tts_model_enable:
            model = get_speech_model(
                application.tts_model_id, application.workspace_id, "tts_model_id", application.tts_model_params_setting
            )
            content = _remove_empty_lines(instance.get("text", ""))

            return model.text_to_speech(content)

    def play_demo_text(self, instance, with_valid=True):
        text = "你好，这里是语音播放测试"
        if with_valid:
            self.is_valid(raise_exception=True)
            PlayDemoTextRequest(data=instance).is_valid(raise_exception=True)
        tts_model_id = instance.pop("tts_model_id")
        model = get_speech_model(tts_model_id, self.data.get("workspace_id"), "tts_model_id", instance)
        return model.text_to_speech(text)


class ApplicationBatchOperateSerializer(serializers.Serializer):
    workspace_id = serializers.CharField(required=True, label=_("Workspace ID"))

    def is_valid(self, *, raise_exception=False):
        super().is_valid(raise_exception=True)

    @transaction.atomic
    def batch_delete(self, instance: Dict, with_valid=True):
        from trigger.handler.simple_tools import deploy
        from trigger.serializers.trigger import TriggerModelSerializer

        if with_valid:
            BatchSerializer(data=instance).is_valid(model=Application, raise_exception=True)
            self.is_valid(raise_exception=True)
        id_list = instance.get("id_list")
        workspace_id = self.data.get("workspace_id")
        id_list = list(
            QuerySet(Application).filter(id__in=id_list, workspace_id=workspace_id).values_list("id", flat=True)
        )

        QuerySet(ApplicationVersion).filter(application_id__in=id_list).delete()
        QuerySet(ResourceMapping).filter(Q(target_id__in=id_list) | Q(source_id__in=id_list)).delete()
        QuerySet(WorkspaceUserResourcePermission).filter(target__in=id_list).delete()

        QuerySet(Application).filter(id__in=id_list, workspace_id=workspace_id).delete()

        trigger_ids = list(
            QuerySet(TriggerTask)
            .filter(source_type="APPLICATION", source_id__in=id_list)
            .values("trigger_id")
            .distinct()
        )
        QuerySet(TriggerTask).filter(source_type="APPLICATION", source_id__in=id_list).delete()

        for trigger_id in trigger_ids:
            trigger = Trigger.objects.filter(id=trigger_id["trigger_id"]).first()
            if trigger and trigger.is_active:
                deploy(TriggerModelSerializer(trigger).data, **{})

        for app_id in id_list:
            schedule_extract_long_term_memory(self.data.get("workspace_id"), app_id, False, None, None)
        return True

    def batch_move(self, instance: Dict, with_valid=True):
        if with_valid:
            BatchMoveSerializer(data=instance).is_valid(model=Application, raise_exception=True)
            self.is_valid(raise_exception=True)
        id_list = instance.get("id_list")
        folder_id = instance.get("folder_id")
        workspace_id = self.data.get("workspace_id")
        folder_id = validate_move_folder(ApplicationFolder, workspace_id, folder_id)

        QuerySet(Application).filter(id__in=id_list, workspace_id=workspace_id).update(folder_id=folder_id)
        return True

    @transaction.atomic
    def batch_clean_time(self, instance: Dict, with_valid=True):
        if with_valid:
            BatchCleanTimeSerializer(data=instance).is_valid(model=Application, raise_exception=True)
            self.is_valid(raise_exception=True)
        id_list = instance.get("id_list")
        workspace_id = self.data.get("workspace_id")
        clean_time = instance.get("clean_time")
        file_clean_time = instance.get("file_clean_time")
        application_count = QuerySet(Application).filter(id__in=id_list, workspace_id=workspace_id).count()
        if application_count != len(id_list):
            raise AppApiException(500, _("Application does not exist"))

        QuerySet(Application).filter(id__in=id_list, workspace_id=workspace_id).update(
            clean_time=clean_time,
            file_clean_time=file_clean_time,
        )
        return True

    def _batch_portal(self, instance, get_permitted_ids, serializer_class, operate):
        """无权限的智能体计入失败；get_permitted_ids 在参数校验通过后才执行。"""
        self.is_valid(raise_exception=True)
        payload = serializer_class(data=instance)
        payload.is_valid(raise_exception=True)
        id_list = payload.validated_data["id_list"]
        category_ids = payload.validated_data.get("category_ids")
        validate_portal_categories(category_ids or [])
        permitted_ids = get_permitted_ids(id_list)
        result_count = batch_portal_operate(permitted_ids, lambda application_id: operate(application_id, category_ids))
        result_count["failed_count"] += len(id_list) - len(permitted_ids)
        return result_count

    def batch_portal_up(self, instance: Dict, get_permitted_ids):
        workspace_id = self.initial_data.get("workspace_id")
        return self._batch_portal(
            instance,
            get_permitted_ids,
            ApplicationBatchPortalCategorySerializer,
            lambda application_id, category_ids: portal_up(application_id, workspace_id, category_ids),
        )

    def batch_portal_down(self, instance: Dict, get_permitted_ids):
        workspace_id = self.initial_data.get("workspace_id")
        return self._batch_portal(
            instance,
            get_permitted_ids,
            ApplicationBatchPortalSerializer,
            lambda application_id, category_ids: portal_down(application_id, workspace_id),
        )

    def batch_portal_category(self, instance: Dict, get_permitted_ids):
        workspace_id = self.initial_data.get("workspace_id")
        return self._batch_portal(
            instance,
            get_permitted_ids,
            ApplicationBatchPortalCategorySerializer,
            lambda application_id, category_ids: edit_portal_categories(application_id, workspace_id, category_ids),
        )


class BatchCleanTimeSerializer(BatchSerializer):
    clean_time = serializers.IntegerField(required=True, min_value=1, max_value=100000, label=_("Clean time"))
    file_clean_time = serializers.IntegerField(required=True, min_value=1, max_value=100000, label=_("File clean time"))

    def is_valid(self, *, model=None, raise_exception=False):
        super().is_valid(model=model, raise_exception=True)
        if not self.data.get("id_list"):
            raise AppApiException(500, _("id list cannot be empty"))
        if self.data.get("file_clean_time") > self.data.get("clean_time"):
            raise AppApiException(500, _("File clean time cannot exceed clean time"))
