# coding=utf-8

from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.views import APIView

from common import result
from common.auth import TokenAuth
from common.auth.authentication import has_permissions
from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from portal.api.portal import PortalAPI
from portal.serializers.application import PortalApplicationQuerySerializer


class PortalApplicationView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get published application list by page"),
        summary=_("Get published application list by page"),
        operation_id=_("Get published application list by page"),  # type: ignore
        parameters=PortalAPI.Application.get_parameters(),
        responses=PortalAPI.Application.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @has_permissions(PermissionConstants.PORTAL_READ, RoleConstants.ADMIN)
    def get(self, request: Request, current_page: int, page_size: int):
        return result.success(PortalApplicationQuerySerializer(data=request.query_params).page(current_page, page_size))
