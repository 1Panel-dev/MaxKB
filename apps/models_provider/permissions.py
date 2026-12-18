from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from common.auth.authentication import get_is_permissions
from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from common.exception.app_exception import AppUnauthorizedFailed
from models_provider.models import Model
from models_provider.tools import workspace_models


WORKSPACE_MODEL_READ_PERMISSIONS = (
    PermissionConstants.MODEL_READ.get_workspace_model_permission(),
    PermissionConstants.MODEL_READ.get_workspace_permission_workspace_manage_role(),
    RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
)


def resource_generation_models(request):
    """Return the system resource models this caller may use for generation."""
    allowed = get_is_permissions(request)
    if not allowed(PermissionConstants.RESOURCE_MODEL_READ, RoleConstants.ADMIN):
        return Model.objects.none()
    if allowed(PermissionConstants.SHARED_MODEL_READ, RoleConstants.ADMIN):
        return Model.objects.all()
    return Model.objects.exclude(workspace_id="None")


def get_generation_model(model_id, context, *, workspace_id=None) -> Model:
    """Resolve a model before streaming, using only the scope supplied by the view."""
    request = context.get("request")
    if getattr(request, "auth", None) is None:
        raise AppUnauthorizedFailed(403, _("No permission to access"))
    system_scope = context.get("system_scope")
    allowed = get_is_permissions(request)
    # Only workspace views bind workspace_id to a route parameter.
    if system_scope is None and workspace_id and workspace_id != "None":
        models = workspace_models(workspace_id)
        if not get_is_permissions(request, workspace_id=workspace_id, model_id=str(model_id))(
            *WORKSPACE_MODEL_READ_PERMISSIONS
        ):
            # A workspace grant makes a shared model available without a private model grant.
            models = models.filter(workspace_id="None")
    elif system_scope == "shared" and allowed(PermissionConstants.SHARED_MODEL_READ, RoleConstants.ADMIN):
        models = Model.objects.filter(workspace_id="None")
    elif system_scope == "resource":
        models = resource_generation_models(request)
    else:
        raise AppUnauthorizedFailed(403, _("No permission to access"))

    try:
        model = models.filter(pk=model_id).first()
    except ValidationError:
        model = None
    if model is None:
        raise AppUnauthorizedFailed(403, _("No permission to access"))
    return model
