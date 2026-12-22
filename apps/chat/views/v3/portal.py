# coding=utf-8
"""
@project: MaxKB
@Author：MaxKB
@file： portal.py
@date：2026/8/14
@desc: 门户视图
"""

from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.views import APIView

from chat.serializers.chat_authentication import PortalAuthProfileSerializer
from common import result
from common.auth import ChatTokenAuth
from common.utils.common import query_params_to_single_dict

from chat.api.portal_api import PortalAPI
from chat.serializers.portal import (
    PortalApplicationCategorySerializer,
    PortalApplicationSerializer,
    PortalConversationQuerySerializer,
    PortalHistoricalConversationSerializer,
)


def get_login_type_args(request: Request):
    """门户授权过滤参数：(登录方式, 是否校验登录方式)；对话用户 API Key 不校验登录方式"""
    return request.user.kwargs.get("login_type"), request.user.kwargs.get("check_login_type", True)


class PortalAuthProfile(APIView):
    @extend_schema(
        methods=["GET"],
        description=_("Get portal authentication information"),
        summary=_("Get portal authentication information"),
        operation_id=_("Get portal authentication information"),  # type: ignore
        parameters=None,
        responses=None,
        tags=[_("V3 Chat")],  # type: ignore
    )
    def get(self, request: Request):
        return result.success(PortalAuthProfileSerializer.profile())


class PortalApplicationView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get published application list by page"),
        summary=_("Get published application list by page"),
        operation_id=_("Get published application list by page"),  # type: ignore
        parameters=PortalAPI.Application.get_parameters(),
        responses=PortalAPI.Application.get_response(),
        tags=[_("V3 Chat")],  # type: ignore
    )
    def get(self, request: Request, current_page: int, page_size: int):
        return result.success(
            PortalApplicationSerializer.Query(data={**query_params_to_single_dict(request.query_params)}).page(
                current_page, page_size, str(request.user.id), *get_login_type_args(request)
            )
        )


class PortalApplicationCategoryView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get published application categories"),
        summary=_("Get published application categories"),
        operation_id=_("Get published application categories"),  # type: ignore
        parameters=None,
        responses=PortalAPI.ApplicationCategory.get_response(),
        tags=[_("V3 Chat")],  # type: ignore
    )
    def get(self, request: Request):
        return result.success(
            PortalApplicationCategorySerializer().list(str(request.user.id), *get_login_type_args(request))
        )


class PortalHistoricalConversationView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get portal historical conversation by page"),
        summary=_("Get portal historical conversation by page"),
        operation_id=_("Get portal historical conversation by page"),  # type: ignore
        parameters=PortalAPI.Conversation.get_parameters(),
        responses=PortalAPI.Conversation.get_response(),
        tags=[_("V3 Chat")],  # type: ignore
    )
    def get(self, request: Request, current_page: int, page_size: int):
        return result.success(
            PortalHistoricalConversationSerializer.Query(
                data={**query_params_to_single_dict(request.query_params)}
            ).page(current_page, page_size, str(request.user.id), *get_login_type_args(request))
        )


class PortalConversationQueryView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get portal application historical conversation by page"),
        summary=_("Get portal application historical conversation by page"),
        operation_id=_("Get portal application historical conversation by page"),  # type: ignore
        parameters=PortalAPI.ConversationQuery.get_parameters(),
        responses=PortalAPI.ConversationQuery.get_response(),
        tags=[_("V3 Chat")],  # type: ignore
    )
    def get(self, request: Request, application_id: str, current_page: int, page_size: int):
        return result.success(
            PortalConversationQuerySerializer(
                data={
                    **query_params_to_single_dict(request.query_params),
                    "application_id": application_id,
                }
            ).page(current_page, page_size, str(request.user.id), *get_login_type_args(request))
        )
