# coding=utf-8
"""
@project: MaxKB
@Author:  虎虎虎
@file:    resource_mapping.py
@desc:    资源映射工具集(唯一来源)。

这些函数只解析 work_flow 的 JSON 结构(nodes/properties/node_data)或实例字段,
据此推导它引用的目标资源并登记到 system_manage.ResourceMapping。与执行引擎无关,
故归属于 ResourceMapping 所在的 system_manage,不放在工作流引擎(flow / workflow)里。
"""

from collections import defaultdict
from functools import reduce
from uuid import UUID

from django.db import transaction
from django.db.models import QuerySet, Value

from application.models import Application
from knowledge.models import Knowledge
from models_provider.models import Model
from system_manage.models.resource_mapping import ResourceMapping, ResourceType
from tools.models import Tool, ToolScope, ToolType, ToolWorkflow

TARGET_MODELS = {
    ResourceType.APPLICATION: Application,
    ResourceType.KNOWLEDGE: Knowledge,
    ResourceType.MODEL: Model,
    ResourceType.TOOL: Tool,
}

# 节点类型 -> 其引用的目标资源 id 提取函数(按资源类型分组),供资源映射登记使用
target_source_node_mapping = {
    "TOOL": {
        "tool-lib-node": lambda n: [n.get("properties").get("node_data").get("tool_lib_id")],
        "ai-chat-node": lambda n: [
            *(n.get("properties").get("node_data").get("mcp_tool_ids") or []),
            *(n.get("properties").get("node_data").get("tool_ids") or []),
            *(n.get("properties").get("node_data").get("skill_tool_ids") or []),
        ],
        "mcp-node": lambda n: [n.get("properties").get("node_data").get("mcp_tool_id")],
        "tool-workflow-lib-node": lambda n: [n.get("properties").get("node_data").get("tool_lib_id")],
    },
    "MODEL": {
        "ai-chat-node": lambda n: [n.get("properties").get("node_data").get("model_id")],
        "question-node": lambda n: [n.get("properties").get("node_data").get("model_id")],
        "speech-to-text-node": lambda n: [n.get("properties").get("node_data").get("stt_model_id")],
        "text-to-speech-node": lambda n: [n.get("properties").get("node_data").get("tts_model_id")],
        "image-to-video-node": lambda n: [n.get("properties").get("node_data").get("model_id")],
        "image-generate-node": lambda n: [n.get("properties").get("node_data").get("model_id")],
        "intent-node": lambda n: [n.get("properties").get("node_data").get("model_id")],
        "image-understand-node": lambda n: [n.get("properties").get("node_data").get("model_id")],
        "parameter-extraction-node": lambda n: [n.get("properties").get("node_data").get("model_id")],
        "video-understand-node": lambda n: [n.get("properties").get("node_data").get("model_id")],
        "reranker-node": lambda n: [n.get("properties").get("node_data").get("reranker_model_id")],
    },
    "KNOWLEDGE": {
        "ai-chat-node": lambda n: n.get("properties").get("node_data").get("skill_knowledge_ids"),
        "search-knowledge-node": lambda n: n.get("properties").get("node_data").get("knowledge_id_list"),
        "knowledge-tool-node": lambda n: n.get("properties").get("node_data").get("knowledge_id_list"),
        "search-document-node": lambda n: n.get("properties").get("node_data").get("knowledge_id_list"),
    },
    "APPLICATION": {
        "application-node": lambda n: [n.get("properties").get("node_data").get("application_id")],
        "ai-chat-node": lambda n: [*(n.get("properties").get("node_data").get("application_ids") or [])],
    },
}


def get_node_handle_callback(source_type, source_id):
    def node_handle_callback(node):
        response = []
        for key, value in target_source_node_mapping.items():
            if node.get("type") in value:
                call = value.get(node.get("type"))
                target_source_id_list = call(node) or []
                for target_source_id in target_source_id_list:
                    if target_source_id:
                        response.append(
                            ResourceMapping(
                                source_type=source_type,
                                target_type=key,
                                source_id=source_id,
                                target_id=target_source_id,
                            )
                        )
        return response

    return node_handle_callback


def get_workflow_resource(workflow, node_handle):
    response = []
    if "nodes" in workflow:
        for node in workflow.get("nodes"):
            rs = node_handle(node)
            if rs:
                for r in rs:
                    response.append(r)
            if node.get("type") == "loop-node":
                r = get_workflow_resource(node.get("properties", {}).get("node_data", {}).get("loop_body"), node_handle)
                for rn in r:
                    response.append(rn)
        return list({(str(item.target_type) + str(item.target_id)): item for item in response}.values())
    return []


def get_application_config_model_ids(application):
    ids = [application.model_id, application.long_term_model_id, application.tts_model_id, application.stt_model_id]
    ids.extend(
        setting.get("model_id")
        for setting in (application.default_model_setting or {}).values()
        if isinstance(setting, dict)
    )
    return [model_id for model_id in ids if model_id]


application_instance_field_call_dict = {
    "TOOL": [
        lambda instance: instance.mcp_tool_ids or [],
        lambda instance: instance.skill_tool_ids or [],
        lambda instance: instance.tool_ids or [],
    ],
    "APPLICATION": [
        lambda instance: instance.application_ids or [],
    ],
    # 仅简易应用写入这两个字段，工作流应用的知识库从节点收集
    "KNOWLEDGE": [
        lambda instance: instance.knowledge_ids or [],
        lambda instance: instance.skill_knowledge_ids or [],
    ],
    "MODEL": [get_application_config_model_ids],
}
knowledge_instance_field_call_dict = {
    "MODEL": [lambda instance: [instance.embedding_model_id] if instance.embedding_model_id else []],
}


def get_instance_resource(instance, source_type, source_id, instance_field_call_dict):
    response = []
    for target_type, call_list in instance_field_call_dict.items():
        target_id_list = reduce(lambda x, y: [*x, *y], [call(instance) for call in call_list], [])
        if target_id_list:
            for target_id in target_id_list:
                response.append(
                    ResourceMapping(
                        source_type=source_type, target_type=target_type, source_id=source_id, target_id=target_id
                    )
                )
    return response


@transaction.atomic
def save_workflow_mapping(workflow, source_type, source_id, other_resource_mapping=None):
    mappings = get_workflow_resource(workflow, get_node_handle_callback(source_type, source_id))
    mappings.extend(other_resource_mapping or [])
    mappings_by_type = defaultdict(dict)
    for mapping in mappings:
        try:
            target_id = UUID(str(mapping.target_id))
        except ValueError:
            continue
        mapping.target_id = str(target_id)
        mappings_by_type[mapping.target_type][target_id] = mapping

    # 合并各类型的主键查询，仅判断目标是否存在，保留当前用户不可见的有效依赖。
    target_queries = [
        TARGET_MODELS[target_type]
        .objects.filter(pk__in=mappings_by_id)
        .order_by()
        .values_list("pk", Value(target_type))
        for target_type, mappings_by_id in mappings_by_type.items()
    ]
    existing_mappings = []
    if target_queries:
        first_query, *other_queries = target_queries
        existing_mappings = [
            mappings_by_type[target_type][target_id]
            for target_id, target_type in first_query.union(*other_queries, all=True)
        ]

    ResourceMapping.objects.filter(source_type=source_type, source_id=source_id).delete()
    ResourceMapping.objects.bulk_create(existing_mappings)


def get_tool_id_list(workflow, with_deep=False):
    _result = []
    for node in workflow.get("nodes", []):
        if node.get("type") == "tool-lib-node":
            tool_id = node.get("properties", {}).get("node_data", {}).get("tool_lib_id")
            if tool_id:
                _result.append(tool_id)
        elif node.get("type") == "loop-node":
            r = get_tool_id_list(node.get("properties", {}).get("node_data", {}).get("loop_body", {}))
            for item in r:
                _result.append(item)
        elif node.get("type") == "tool-workflow-lib-node":
            tool_id = node.get("properties", {}).get("node_data", {}).get("tool_lib_id")
            if tool_id:
                _result.append(tool_id)
        elif node.get("type") == "ai-chat-node":
            node_data = node.get("properties", {}).get("node_data", {})
            mcp_tool_ids = node_data.get("mcp_tool_ids") or []
            skill_tool_ids = node_data.get("skill_tool_ids") or []
            tool_ids = node_data.get("tool_ids") or []
            for _id in mcp_tool_ids + tool_ids + skill_tool_ids:
                _result.append(_id)
        elif node.get("type") == "mcp-node":
            mcp_tool_id = node.get("properties", {}).get("node_data", {}).get("mcp_tool_id")
            if mcp_tool_id:
                _result.append(mcp_tool_id)
    if with_deep:
        workflow_list = QuerySet(Tool).filter(id__in=_result, tool_type=ToolType.WORKFLOW)
        tool_work_flow_list = QuerySet(ToolWorkflow).filter(tool_id__in=[wl.id for wl in workflow_list])
        for tool_work_flow in tool_work_flow_list:
            child_tool_id_list = get_child_tool_id_list(tool_work_flow.work_flow, [])
            for c in child_tool_id_list:
                _result.append(c)
    return _result


def get_child_tool_id_list(work_flow, response):
    tool_id_list = get_tool_id_list(work_flow, False)
    tool_id_list = [tool_id for tool_id in tool_id_list if len([r for r in response if r == tool_id]) == 0]
    tool_list = []
    if len(tool_id_list) > 0:
        tool_list = QuerySet(Tool).filter(id__in=tool_id_list).exclude(scope=ToolScope.SHARED)
        work_flow_tools = [tool for tool in tool_list if tool.tool_type == ToolType.WORKFLOW]
        if len(work_flow_tools) > 0:
            work_flow_tool_dict = {
                tw.tool_id: tw for tw in QuerySet(ToolWorkflow).filter(tool_id__in=[t.id for t in work_flow_tools])
            }
            for tool in tool_list:
                response.append(str(tool.id))
                if tool.tool_type == ToolType.WORKFLOW:
                    get_child_tool_id_list(work_flow_tool_dict.get(tool.id).work_flow, response)
        else:
            for tool in tool_list:
                response.append(str(tool.id))
    return response
