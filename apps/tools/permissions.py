from django.utils.translation import gettext_lazy as _

from common.auth.authentication import get_is_permissions
from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from common.auth.struct.aggregate_permission import ViewPermission
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.exception.app_exception import AppUnauthorizedFailed
from common.utils.common import is_valid_uuid
from common.utils.file_reference import validate_owned_upload
from knowledge.models import File, FileSourceType
from tools.models import Tool, ToolScope, ToolType


WORKSPACE_TOOL_EDIT_PERMISSIONS = (
    PermissionConstants.TOOL_EDIT.get_workspace_tool_permission(),
    PermissionConstants.TOOL_EDIT.get_workspace_permission_workspace_manage_role(),
    RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
)


def get_skill_source_file(file_id, *, user_id, workspace_id, scope, request) -> File:
    file = File.objects.select_for_update().filter(pk=file_id).first()
    if file is None or file.source_type != FileSourceType.TOOL:
        return validate_owned_upload(file, user_id)

    # 复制只能使用本人在当前范围创建的技能当前绑定的压缩包。
    if (
        not is_valid_uuid(file.source_id)
        or not Tool.objects.filter(
            pk=file.source_id,
            code=str(file.pk),
            tool_type=ToolType.SKILL,
            scope=scope,
            workspace_id=workspace_id,
            user_id=user_id,
        ).exists()
    ):
        raise AppUnauthorizedFailed(403, _("No permission to access"))

    # 共享工具入口已校验系统创建权限，工作空间复制还要求原技能的编辑权限。
    if scope == ToolScope.WORKSPACE:
        allowed = request is not None and get_is_permissions(
            request, workspace_id=workspace_id, tool_id=file.source_id
        )(*WORKSPACE_TOOL_EDIT_PERMISSIONS)
    else:
        allowed = scope == ToolScope.SHARED and workspace_id == "None"
    if not allowed:
        raise AppUnauthorizedFailed(403, _("No permission to access"))
    return file


def get_tool_read_permission(request, kwargs):
    """Shared tool details follow workspace authorization and list permissions."""
    get_authorized_tool = DatabaseModelManage.get_model("get_authorized_tool")
    if get_authorized_tool is not None:
        shared_tools = Tool.objects.filter(id=kwargs["tool_id"], scope=ToolScope.SHARED)
        if get_authorized_tool(shared_tools, kwargs["workspace_id"]).exists():
            return ViewPermission(
                roles=[RoleConstants.USER.get_workspace_role()],
                permissions=[
                    PermissionConstants.TOOL_READ.get_workspace_permission(),
                    PermissionConstants.TOOL_READ.get_workspace_tool_permission(),
                ],
            )
    return PermissionConstants.TOOL_READ.get_workspace_tool_permission()(request, kwargs)
