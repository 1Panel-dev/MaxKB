# coding=utf-8

import json

from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.views import APIView

from common import result
from common.auth import TokenAuth
from common.auth.authentication import has_permissions
from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from common.log.log import log
from common.utils.common import query_params_to_single_dict
from portal.api.category import PortalCategoryAPI
from portal.serializers.category import (
    PortalCategoryApplicationQuerySerializer,
    PortalCategoryApplicationsSerializer,
    PortalCategoryBatchDeleteSerializer,
    PortalCategoryCreateSerializer,
    PortalCategoryDeleteSerializer,
    PortalCategoryListSerializer,
    PortalCategoryOptionSerializer,
    PortalCategoryRenameSerializer,
    PortalCategorySortSerializer,
)


def _get_query_workspace_ids(query_params):
    values = query_params.getlist("workspace_ids")
    if len(values) == 1:
        try:
            parsed_value = json.loads(values[0])
        except (TypeError, ValueError):
            parsed_value = None
        if isinstance(parsed_value, list):
            values = parsed_value
    return [value for value in values if value] or None


class PortalCategoryView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get portal categories"),
        summary=_("Get portal categories"),
        operation_id=_("Get portal categories"),  # type: ignore
        parameters=PortalCategoryAPI.List.get_parameters(),
        responses=PortalCategoryAPI.List.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_READ, RoleConstants.ADMIN)
    def get(self, request: Request):
        return result.success(
            PortalCategoryListSerializer(data=query_params_to_single_dict(request.query_params)).list()
        )

    @extend_schema(
        methods=["POST"],
        description=_("Create portal categories"),
        summary=_("Create portal categories"),
        operation_id=_("Create portal categories"),  # type: ignore
        request=PortalCategoryAPI.Create.get_request(),
        responses=PortalCategoryAPI.Create.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @log(menu="Portal", operate="Create portal categories")
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_CREATE, RoleConstants.ADMIN)
    def post(self, request: Request):
        return result.success(PortalCategoryCreateSerializer(data=request.data).insert())


class PortalCategoryOptionView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get portal category options"),
        summary=_("Get portal category options"),
        operation_id=_("Get portal category options"),  # type: ignore
        responses=PortalCategoryAPI.Options.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_READ, RoleConstants.ADMIN)
    def get(self, request: Request):
        return result.success(PortalCategoryOptionSerializer().list())


class PortalCategorySortView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["PUT"],
        description=_("Sort portal categories"),
        summary=_("Sort portal categories"),
        operation_id=_("Sort portal categories"),  # type: ignore
        request=PortalCategoryAPI.Sort.get_request(),
        responses=PortalCategoryAPI.Sort.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @log(menu="Portal", operate="Sort portal categories")
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_EDIT, RoleConstants.ADMIN)
    def put(self, request: Request):
        return result.success(PortalCategorySortSerializer(data=request.data).sort())


class PortalCategoryBatchDeleteView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["PUT"],
        description=_("Batch delete portal categories"),
        summary=_("Batch delete portal categories"),
        operation_id=_("Batch delete portal categories"),  # type: ignore
        request=PortalCategoryAPI.BatchDelete.get_request(),
        responses=PortalCategoryAPI.BatchDelete.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @log(menu="Portal", operate="Batch delete portal categories")
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_DELETE, RoleConstants.ADMIN)
    def put(self, request: Request):
        return result.success(PortalCategoryBatchDeleteSerializer(data=request.data).delete())


class PortalCategoryOperateView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["PUT"],
        description=_("Rename portal category"),
        summary=_("Rename portal category"),
        operation_id=_("Rename portal category"),  # type: ignore
        request=PortalCategoryAPI.Rename.get_request(),
        responses=PortalCategoryAPI.Rename.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @log(menu="Portal", operate="Rename portal category")
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_EDIT, RoleConstants.ADMIN)
    def put(self, request: Request, category_id: str):
        return result.success(PortalCategoryRenameSerializer(data={**request.data, "category_id": category_id}).edit())

    @extend_schema(
        methods=["DELETE"],
        description=_("Delete portal category"),
        summary=_("Delete portal category"),
        operation_id=_("Delete portal category"),  # type: ignore
        responses=PortalCategoryAPI.Delete.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @log(menu="Portal", operate="Delete portal category")
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_DELETE, RoleConstants.ADMIN)
    def delete(self, request: Request, category_id: str):
        return result.success(PortalCategoryDeleteSerializer(data={"category_id": category_id}).delete())


class PortalCategoryApplicationView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get applications in a portal category"),
        summary=_("Get applications in a portal category"),
        operation_id=_("Get applications in a portal category"),  # type: ignore
        parameters=PortalCategoryAPI.Applications.get_parameters(),
        responses=PortalCategoryAPI.Applications.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_READ, RoleConstants.ADMIN)
    def get(self, request: Request, category_id: str, current_page: int, page_size: int):
        d = PortalCategoryApplicationQuerySerializer(
            data={
                "category_id": category_id,
                "name": request.query_params.get("name", None),
                "create_user": request.query_params.get("create_user") or None,
                "workspace_ids": _get_query_workspace_ids(request.query_params),
            }
        )
        return result.success(d.page(current_page, page_size))


class PortalCategoryApplicationOperateView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["POST"],
        description=_("Link applications to a portal category"),
        summary=_("Link applications to a portal category"),
        operation_id=_("Link applications to a portal category"),  # type: ignore
        request=PortalCategoryAPI.ApplicationsOperate.get_request(),
        responses=PortalCategoryAPI.ApplicationsOperate.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @log(menu="Portal", operate="Link applications to a portal category")
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_EDIT, RoleConstants.ADMIN)
    def post(self, request: Request, category_id: str):
        return result.success(
            PortalCategoryApplicationsSerializer(data={**request.data, "category_id": category_id}).link()
        )


class PortalCategoryApplicationUnlinkView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get applications not in a portal category"),
        summary=_("Get applications not in a portal category"),
        operation_id=_("Get applications not in a portal category"),  # type: ignore
        parameters=PortalCategoryAPI.Applications.get_parameters(),
        responses=PortalCategoryAPI.Applications.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_READ, RoleConstants.ADMIN)
    def get(self, request: Request, category_id: str, current_page: int, page_size: int):
        d = PortalCategoryApplicationQuerySerializer(
            data={
                "category_id": category_id,
                "name": request.query_params.get("name", None),
                "create_user": request.query_params.get("create_user") or None,
                "workspace_ids": _get_query_workspace_ids(request.query_params),
            }
        )
        return result.success(d.page(current_page, page_size, is_linked=False))


class PortalCategoryApplicationUnlinkOperateView(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["POST"],
        description=_("Unlink applications from a portal category"),
        summary=_("Unlink applications from a portal category"),
        operation_id=_("Unlink applications from a portal category"),  # type: ignore
        request=PortalCategoryAPI.ApplicationsOperate.get_request(),
        responses=PortalCategoryAPI.ApplicationsOperate.get_response(),
        tags=[_("Portal")],  # type: ignore
    )
    @log(menu="Portal", operate="Unlink applications from a portal category")
    @has_permissions(PermissionConstants.APPLICATION_CATEGORY_EDIT, RoleConstants.ADMIN)
    def post(self, request: Request, category_id: str):
        return result.success(
            PortalCategoryApplicationsSerializer(data={**request.data, "category_id": category_id}).unlink()
        )
