from django.utils.translation import gettext_lazy as _

from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from common.auth.struct.aggregate_permission import AggregatePermission
from common.exception.app_exception import BadRequest400
from trigger.models import TriggerTaskTypeChoices


def source_trigger_permission(action, *, system=False):
    def resolve(request, kwargs):
        source_type = kwargs["source_type"]
        if source_type not in TriggerTaskTypeChoices.values:
            raise BadRequest400(400, _("Invalid source type"))
        if system:
            return AggregatePermission(
                roles=[RoleConstants.ADMIN],
                permissions=[PermissionConstants[f"RESOURCE_{source_type}_TRIGGER_{action}"]],
            )
        permission = PermissionConstants[f"{source_type}_TRIGGER_{action}"]
        return AggregatePermission(
            roles=[RoleConstants.WORKSPACE_MANAGE.get_workspace_role()],
            permissions=[
                permission._build_workspace_permission(resource_id_key="source_id"),
                permission.get_workspace_permission_workspace_manage_role(),
            ],
        )

    return resolve
