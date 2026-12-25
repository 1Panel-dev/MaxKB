from types import SimpleNamespace

from common.auth.authentication import get_is_permissions
from common.auth.constants.permission_constants import PermissionConstants
from common.database_model_manage.database_model_manage import DatabaseModelManage
from tools.models import Tool, ToolScope, ToolType, ToolWorkflow
from common.auth.constants.role_constants import RoleConstants
from common.auth.handle.impl.user_token import get_auth
from common.exception.app_exception import AppApiException
from django.utils.translation import gettext_lazy as _
from users.models import User


def authorized_resource_ids(resources, user_id, workspace_id, kind, permission):
    if not user_id or not workspace_id:
        return []
    user = User.objects.filter(id=user_id, is_active=True).first()
    if user is None:
        return []
    request = SimpleNamespace(user=user, auth=get_auth(user))
    permissions = (
        RoleConstants.ADMIN,
        RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
        permission.get_workspace_permission_workspace_manage_role(),
        getattr(permission, f"get_workspace_{kind}_permission")(),
    )
    ids = resources.filter(workspace_id=workspace_id).values_list("id", flat=True)
    return [
        str(pk)
        for pk in ids
        if get_is_permissions(request, workspace_id=workspace_id, **{f"{kind}_id": str(pk)})(*permissions)
    ]


def require_authorized_ids(requested, authorized):
    if set(map(str, requested)) - set(map(str, authorized)):
        raise AppApiException(403, _("No permission to access"))


def get_authorized_tool_ids(user_id, workspace_id, tool_ids):
    if not tool_ids or not user_id or not workspace_id:
        return []
    tools = Tool.objects.filter(id__in=tool_ids)
    local = authorized_resource_ids(
        tools.exclude(scope=ToolScope.SHARED), user_id, workspace_id, "tool", PermissionConstants.TOOL_READ
    )
    authorize_shared = DatabaseModelManage.get_model("get_authorized_tool")
    if authorize_shared is None:
        return local
    user = User.objects.filter(id=user_id, is_active=True).first()
    if user is None:
        return []
    request = SimpleNamespace(user=user, auth=get_auth(user))
    shared = authorize_shared(tools.filter(scope=ToolScope.SHARED), workspace_id).values_list("id", flat=True)
    if workspace_id == "None":
        if get_is_permissions(request)(RoleConstants.ADMIN, PermissionConstants.SHARED_TOOL_READ):
            local.extend(map(str, shared))
        return local
    for pk in shared:
        if get_is_permissions(request, workspace_id=workspace_id, tool_id=str(pk))(
            RoleConstants.ADMIN,
            RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
            RoleConstants.USER.get_workspace_role(),
            PermissionConstants.TOOL_READ.get_workspace_permission(),
            PermissionConstants.TOOL_READ.get_workspace_tool_permission(),
            PermissionConstants.TOOL_READ.get_workspace_permission_workspace_manage_role(),
        ):
            local.append(str(pk))
    return local


def require_workflow_tools(tool_ids, user_id, workspace_id):
    if tool_ids:
        require_authorized_ids(tool_ids, get_authorized_tool_ids(user_id, workspace_id, tool_ids))


def _detach_unavailable_tools(work_flow, unavailable_ids):
    from application.serializers.application import _workflow_nodes

    for node, data in _workflow_nodes(work_flow):
        node_type = node.get("type")
        if node_type in ("tool-lib-node", "tool-workflow-lib-node") and str(data.get("tool_lib_id")) in unavailable_ids:
            # 保留节点、连线和输入配置，清除绑定及画布缓存的工具信息。
            for key in ("tool_lib_id", "id", "code", "init_params"):
                data.pop(key, None)
            node["properties"]["status"] = 500
        if str(data.get("mcp_tool_id")) in unavailable_ids:
            data["mcp_tool_id"] = ""
            if node_type == "mcp-node" and data.get("mcp_source") == "referencing":
                data["mcp_servers"] = ""
        for key in ("tool_ids", "mcp_tool_ids", "skill_tool_ids"):
            if data.get(key):
                data[key] = [pk for pk in data[key] if str(pk) not in unavailable_ids]


def validate_workflow_references(work_flow, user_id, workspace_id, created_ids=(), *, is_import=False):
    from application.serializers.application import get_bound_tool_ids, validate_application_bindings

    bindings = {"work_flow": work_flow}
    created_ids = set(map(str, created_ids))
    tool_ids = set(get_bound_tool_ids(bindings)) - created_ids
    # 仅处理导入到工作空间的引用，系统共享资源仍按原权限校验。
    if is_import and user_id and workspace_id and workspace_id != "None":
        authorized_ids = set(get_authorized_tool_ids(user_id, workspace_id, tool_ids))
        if unavailable_ids := tool_ids - authorized_ids:
            # 共享工具不随包导出，跳过导入的子工具也可能在目标环境中不存在。
            # 已有非共享工具仍须授权，以数据库为准，不信任导入包中的 scope。
            if not Tool.objects.filter(id__in=unavailable_ids).exclude(scope=ToolScope.SHARED).exists():
                _detach_unavailable_tools(work_flow, unavailable_ids)
                tool_ids = set(get_bound_tool_ids(bindings)) - created_ids
            require_authorized_ids(tool_ids, authorized_ids)
    else:
        require_workflow_tools(tool_ids, user_id, workspace_id)
    validate_application_bindings(user_id, workspace_id, bindings)


def get_exportable_tools(bindings, workspace_id, user_id):
    """Expand only workspace tools the caller may export, once per tool."""
    from application.serializers.application import get_bound_tool_ids

    pending = set(get_bound_tool_ids(bindings))
    visited = set()
    result = []
    while pending:
        visited.update(pending)
        tools = list(Tool.objects.filter(id__in=pending).exclude(scope=ToolScope.SHARED))
        ids = [str(tool.id) for tool in tools]
        if ids:
            authorized = authorized_resource_ids(
                Tool.objects.filter(id__in=ids), user_id, workspace_id, "tool", PermissionConstants.TOOL_EXPORT
            )
            require_authorized_ids(ids, authorized)
        result.extend(tools)
        child_ids = [tool.id for tool in tools if tool.tool_type == ToolType.WORKFLOW]
        workflows = ToolWorkflow.objects.filter(tool_id__in=child_ids).values_list("work_flow", flat=True)
        pending = {pk for flow in workflows for pk in get_bound_tool_ids({"work_flow": flow})} - visited
    return result
