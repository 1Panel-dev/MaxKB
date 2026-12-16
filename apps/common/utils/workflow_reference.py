from django.db.models import QuerySet

from common.exception.app_exception import AppUnauthorizedFailed
from common.utils.shared_resource_auth import filter_authorized_ids
from tools.models import Tool, ToolScope


def _detach_shared_tools(work_flow, unavailable_ids):
    for node in work_flow.get('nodes') or []:
        node_type = node.get('type')
        properties = node.get('properties') or {}
        data = properties.get('node_data') or {}
        if node_type in ('tool-lib-node', 'tool-workflow-lib-node') and str(data.get('tool_lib_id')) in unavailable_ids:
            # 保留节点、输入配置和连线，清除工具绑定及画布缓存的工具信息。
            for key in ('tool_lib_id', 'id', 'code', 'init_params'):
                data.pop(key, None)
            properties['status'] = 500
        if str(data.get('mcp_tool_id')) in unavailable_ids:
            data['mcp_tool_id'] = ''
            if node_type == 'mcp-node' and data.get('mcp_source') == 'referencing':
                data['mcp_servers'] = ''
        for key in ('tool_ids', 'mcp_tool_ids', 'skill_tool_ids'):
            if data.get(key):
                data[key] = [pk for pk in data[key] if str(pk) not in unavailable_ids]
        if node_type == 'loop-node':
            _detach_shared_tools(data.get('loop_body') or {}, unavailable_ids)


def validate_resource_references(instance, workspace_id, user_id, created_tool_ids=(), *, is_import=False):
    # Import lazily: application and tool serializers both use this boundary.
    from application.serializers.application import (
        _walk_workflow_nodes, get_bound_application_ids, get_bound_tool_ids, validate_bound_tool_permissions,
    )

    if not user_id:
        raise AppUnauthorizedFailed(403, 'No permission to access')
    created_tool_ids = {str(value) for value in created_tool_ids}
    tool_ids = [value for value in get_bound_tool_ids(instance) if value not in created_tool_ids]
    visible_ids = set(filter_authorized_ids('tool', tool_ids, workspace_id))
    if is_import and instance.get('work_flow') and (unavailable_ids := set(tool_ids) - visible_ids):
        # 共享工具不随包导出。跨实例导入时，仅对目标库中不存在的工具采信节点的共享标记。
        shared_ids = set()
        for pk, scope in QuerySet(Tool).filter(id__in=unavailable_ids).values_list('id', 'scope'):
            if scope != ToolScope.SHARED:
                raise AppUnauthorizedFailed(403, 'No permission to access')
            shared_ids.add(str(pk))
        if missing_ids := unavailable_ids - shared_ids:
            def collect_shared(data):
                tool_id = str(data.get('tool_lib_id'))
                if tool_id in missing_ids and data.get('scope') == ToolScope.SHARED:
                    shared_ids.add(tool_id)

            _walk_workflow_nodes(instance['work_flow'], collect_shared)
        if shared_ids:
            _detach_shared_tools(instance['work_flow'], shared_ids)
            tool_ids = [value for value in get_bound_tool_ids(instance) if value not in created_tool_ids]
    if any(value not in visible_ids for value in tool_ids):
        raise AppUnauthorizedFailed(403, 'No permission to access')
    validate_bound_tool_permissions(user_id, workspace_id, {
        'tool_ids': tool_ids,
        'application_ids': get_bound_application_ids(instance),
    })


def get_exportable_tools(tool_ids, workspace_id, user_id):
    tools = list(QuerySet(Tool).filter(id__in=tool_ids).exclude(scope=ToolScope.SHARED))
    # Sharing grants use of a tool, not redistribution of its code/package.
    if any(tool.workspace_id != workspace_id for tool in tools):
        raise AppUnauthorizedFailed(403, 'No permission to access')
    validate_resource_references({'tool_ids': [str(tool.id) for tool in tools]}, workspace_id, user_id)
    return tools
