"""
@project: MaxKB
@Author: niu
@file: application_chat_link.py
@date: 2026/2/9 10:44
@desc:
"""

from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.views import APIView

from application.api.application_chat_link import (
    ChatRecordDetailShareAPI,
    ChatRecordLinkAPI,
    ChatShareLinkOperateAPI,
    ChatShareLinkPageAPI,
)
from application.serializers.application_chat_link import (
    ChatRecordShareLinkSerializer,
    ChatShareLinkDetailSerializer,
    ChatShareLinkOperateSerializer,
    ChatShareLinkQuerySerializer,
)
from common import result
from common.auth import ChatTokenAuth
from common.auth.authentication import has_permissions
from common.auth.constants.chat_permission_constants import ChatPermissionConstants


class ChatRecordLinkView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        description=_("Generate share link"),
        summary=_("Generate share link"),
        operation_id=_("Generate share link"),  # type: ignore
        request=ChatRecordLinkAPI.get_request(),
        parameters=ChatRecordLinkAPI.get_parameters(),
        responses=ChatRecordLinkAPI.get_response(),
        tags=[_("Chat record link")],  # type: ignore
    )
    def post(self, request: Request, application_id: str, chat_id: str):
        return result.success(
            ChatRecordShareLinkSerializer(
                data={"application_id": application_id, "chat_id": chat_id, "user_id": request.user.id}
            ).generate_link(request.data)
        )


class ChatRecordDetailView(APIView):
    @extend_schema(
        methods=["GET"],
        description=_("Get chat record by share link"),
        summary=_("Get chat record by share link"),
        operation_id=_("Get chat record by share link"),  # type: ignore
        parameters=ChatRecordDetailShareAPI.get_parameters(),
        responses=ChatRecordDetailShareAPI.get_response(),
        tags=[_("Chat record link")],  # type: ignore
    )
    def get(self, request, link: str):
        return result.success(ChatShareLinkDetailSerializer(data={"link": link}).get_record_list())


class ChatShareLinkView(APIView):
    class PageView(APIView):
        authentication_classes = [ChatTokenAuth]

        @extend_schema(
            methods=["GET"],
            description=_("Get share link list by page"),
            summary=_("Get share link list by page"),
            operation_id=_("Get share link list by page"),  # type: ignore
            parameters=ChatShareLinkPageAPI.get_parameters(),
            responses=ChatShareLinkPageAPI.get_response(),
            tags=[_("Chat record link")],  # type: ignore
        )
        @has_permissions(ChatPermissionConstants.get_aggregate_permissions())
        def get(self, request: Request, application_id: str, current_page: int, page_size: int):
            return result.success(
                ChatShareLinkQuerySerializer(
                    data={
                        "application_id": application_id,
                        "user_id": request.user.id,
                        "abstract": request.query_params.get("abstract"),
                    }
                ).page(current_page, page_size)
            )

    class Operate(APIView):
        authentication_classes = [ChatTokenAuth]

        @extend_schema(
            methods=["DELETE"],
            description=_("Delete share link"),
            summary=_("Delete share link"),
            operation_id=_("Delete share link"),  # type: ignore
            parameters=ChatShareLinkOperateAPI.get_parameters(),
            responses=ChatShareLinkOperateAPI.get_response(),
            tags=[_("Chat record link")],  # type: ignore
        )
        @has_permissions(ChatPermissionConstants.get_aggregate_permissions())
        def delete(self, request: Request, application_id: str, link: str):
            return result.success(
                ChatShareLinkOperateSerializer(
                    data={"application_id": application_id, "user_id": request.user.id, "link": link}
                ).delete()
            )
