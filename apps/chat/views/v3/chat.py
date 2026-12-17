# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： chat.py
@date：2025/6/6 11:18
@desc:
"""

import json
import uuid

from django.core.cache import cache
from django.http import HttpResponse
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiResponse, extend_schema
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter
from rest_framework.parsers import MultiPartParser
from rest_framework.request import Request
from rest_framework.views import APIView
from common.bus import emit
from application.api.application_api import SpeechToTextAPI, TextToSpeechAPI
from application.models import ChatUserType, ChatSourceChoices, ApplicationAccessToken, Chat, ChatRecord
from chat.api.chat_api import ChatAPI
from chat.api.chat_authentication_api import ChatAuthenticationAPI, ChatAuthenticationProfileAPI, ChatOpenAPI, OpenAIAPI
from chat.serializers.chat import (
    OpenAIChatSerializer,
    ChatSerializers,
    OpenChatSerializers,
    ResumeSerializers,
    SpeechToTextSerializers,
    TextToSpeechSerializers,
)
from chat.serializers.chat_authentication import (
    AnonymousAuthenticationSerializer,
    ApplicationProfileSerializer,
    ChatAuthProfileSerializer,
)
from common.auth import ChatTokenAuth
from common.auth.authentication import get_is_permissions, has_permissions
from common.auth.common import ChatToken
from common.auth.constants.chat_permission_constants import ChatPermissionConstants
from common.auth.constants.operate_constants import Operate
from common.auth.file_auth_cookie import (  # noqa: F401  FILE_AUTH_COOKIE 供原有引用方继续从本模块导入
    FILE_AUTH_COOKIE,
    delete_file_auth_cookie,
    get_chat_file_auth_cookie_path,
    get_request_token,
    set_file_auth_cookie,
)
from common.constants.authentication_type import AuthenticationType
from common.constants.cache_version import Cache_Version
from common.exception.app_exception import AppApiException, AppUnauthorizedFailed
from common.log.log import _get_ip_address, log, record_log
from common.result import DefaultResultSerializer, ResultStringSerializer, result
from common.utils.rsa_util import decrypt
from knowledge.models import FileSourceType
from maxkb.const import CONFIG
from models_provider.api.model import DefaultModelResponse
from oss.serializers.file import FileSerializer
from system_manage.serializers.chat_user import (
    ChatUserLanguageSerializer,
    ChatUserProfileSerializer,
    RePasswordSerializer,
)
from chat.serializers.chat_user_serializer import ChatUserAccessTokenV3Serializer
from system_manage.serializers.chat_user_serializer import ChatUserAccessTokenSerializer
from users.api import CaptchaAPI, LoginAPI
from users.api.user import ResetPasswordAPI, UserProfileAPI
from users.serializers.login import CaptchaSerializer
from users.views import get_re_password_details


def stream_image(response):
    """生成器函数，用于流式传输图片数据"""
    for chunk in response.iter_content(chunk_size=4096):
        if chunk:  # 过滤掉保持连接的空块
            yield chunk


class OpenAIView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        description=_("OpenAI Interface Dialogue"),
        summary=_("OpenAI Interface Dialogue"),
        operation_id=_("V3 OpenAI Interface Dialogue"),  # type: ignore
        request=OpenAIAPI.get_request(),
        responses=None,
        tags=[_("V3 Chat")],  # type: ignore
    )
    @has_permissions(ChatPermissionConstants.get_aggregate_permissions())
    def post(self, request: Request, application_id: str):
        ip_address = _get_ip_address(request)
        return OpenAIChatSerializer(
            data={
                "application_id": application_id,
                "chat_user_id": request.user.id,
                "chat_user_type": request.user.type,
                "ip_address": ip_address,
                "source": {"type": ChatSourceChoices.API_CALL.value},
            }
        ).chat(request.data)


class AnonymousAuthentication(APIView):
    def options(self, request, *args, **kwargs):
        return HttpResponse(
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Credentials": "true",
                "Access-Control-Allow-Methods": "POST",
                "Access-Control-Allow-Headers": "Origin,Content-Type,Cookie,Accept,Token",
            },
        )

    @extend_schema(
        methods=["POST"],
        description=_("Application Anonymous Certification"),
        summary=_("Application Anonymous Certification"),
        operation_id=_("V3 Application Anonymous Certification"),  # type: ignore
        request=ChatAuthenticationAPI.get_request(),
        parameters=ChatAuthenticationAPI.get_parameters(),
        responses=None,
        tags=[_("V3 Chat")],  # type: ignore
    )
    def post(self, request: Request):
        serializer = AnonymousAuthenticationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token = serializer.auth(request)
        response = result.success(
            token,
            headers={
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Credentials": "true",
                "Access-Control-Allow-Methods": "POST",
                "Access-Control-Allow-Headers": "Origin,Content-Type,Cookie,Accept,Token",
            },
        )
        return set_file_auth_cookie(
            request, response, token, get_chat_user_cookie_path(request.data.get("access_token"))
        )


class ApplicationProfile(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get application related information"),
        summary=_("Get application related information"),
        operation_id=_("V3 Get application related information"),  # type: ignore
        request=None,
        responses=None,
        tags=[_("V3 Chat")],  # type: ignore
    )
    @has_permissions(ChatPermissionConstants.get_aggregate_permissions())
    def get(self, request: Request, application_id: str):
        return result.success(ApplicationProfileSerializer(data={"application_id": application_id}).profile())


class ChatAuthProfile(APIView):
    @extend_schema(
        methods=["GET"],
        description=_("Get application authentication information"),
        summary=_("Get application authentication information"),
        operation_id=_("V3 Get application authentication information"),  # type: ignore
        parameters=ChatAuthenticationProfileAPI.get_parameters(),
        responses={
            200: OpenApiResponse(
                response=DefaultResultSerializer,
                description=_("Success"),
            ),
            400: OpenApiResponse(
                response=ResultStringSerializer,
                description=_("access_token is required"),
            ),
        },
        tags=[_("V3 Chat")],  # type: ignore
    )
    def get(self, request: Request):
        return result.success(
            ChatAuthProfileSerializer(data={"access_token": request.query_params.get("access_token")}).profile()
        )


class ChatView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        description=_("dialogue"),
        summary=_("dialogue"),
        operation_id=_("V3 dialogue"),  # type: ignore
        request=ChatAPI.get_request(),
        parameters=ChatAPI.get_parameters(),
        responses=None,
        tags=[_("V3 Chat")],  # type: ignore
    )
    @has_permissions(ChatPermissionConstants.get_aggregate_permissions())
    def post(self, request: Request, application_id: str, chat_id: str):
        ip_address = _get_ip_address(request)
        return ChatSerializers(
            data={
                "chat_id": chat_id,
                "chat_user_id": request.user.id,
                "chat_user_type": request.user.type,
                "application_id": application_id,
                "debug": False,
                "ip_address": ip_address,
                "source": {
                    "type": ChatSourceChoices.API_CALL.value
                    if request.user.type == ChatUserType.APPLICATION_API_KEY.value
                    else ChatSourceChoices.ONLINE.value
                },
            }
        ).chat(request.data)


class OpenView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["GET"],
        description=_("Get the session id according to the application id"),
        summary=_("Get the session id according to the application id"),
        operation_id=_("V3 Get the session id according to the application id"),  # type: ignore
        parameters=ChatOpenAPI.get_parameters(),
        responses=None,
        tags=[_("V3 Chat")],  # type: ignore
    )
    @has_permissions(ChatPermissionConstants.get_aggregate_permissions())
    def get(self, request: Request, application_id: str):
        ip_address = _get_ip_address(request)
        return result.success(
            OpenChatSerializers(
                data={
                    "application_id": application_id,
                    "chat_user_id": request.user.id,
                    "chat_user_type": request.user.type,
                    "ip_address": ip_address,
                    "source": {
                        "type": ChatSourceChoices.API_CALL.value
                        if request.user.type == ChatUserType.APPLICATION_API_KEY.value
                        else ChatSourceChoices.ONLINE.value
                    },
                    "debug": False,
                }
            ).open()
        )


class CancelWorkflowView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        description=_("Cancel running workflow"),
        summary=_("Cancel running workflow"),
        operation_id=_("V3 Cancel running workflow"),  # type: ignore
        parameters=[
            OpenApiParameter(
                name="chat_id", type=OpenApiTypes.UUID, location=OpenApiParameter.PATH, description=_("Chat ID")
            ),
        ],
        responses=None,
        tags=[_("V3 Chat")],  # type: ignore
    )
    def post(self, request: Request, chat_id: str):
        # 只能取消自己的对话，且当前令牌仍有权访问该对话所属应用
        try:
            chat_id = str(uuid.UUID(chat_id))
        except ValueError:
            raise AppUnauthorizedFailed(403, _("No permission to access"))
        chat = Chat.objects.filter(id=chat_id, chat_user_id=str(request.user.id)).only("application_id").first()
        if chat is None or not get_is_permissions(request, application_id=str(chat.application_id))(
            ChatPermissionConstants.get_aggregate_permissions()
        ):
            raise AppUnauthorizedFailed(403, _("No permission to access"))
        emit("cancel_chat", {"chat_id": chat_id})
        return result.success({"status": "cancelled", "chat_id": chat_id})


class ResumeStreamView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        description=_("Resume stream for workflow"),
        summary=_("Resume stream for workflow"),
        operation_id=_("V3 Resume stream for workflow"),  # type: ignore
        parameters=[
            OpenApiParameter(
                name="application_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                description=_("Application ID"),
            ),
            OpenApiParameter(
                name="chat_id", type=OpenApiTypes.UUID, location=OpenApiParameter.PATH, description=_("Chat ID")
            ),
            OpenApiParameter(
                name="chat_record_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                description=_("Conversation record id"),
            ),
        ],
        responses=None,
        tags=[_("V3 Chat")],  # type: ignore
    )
    @has_permissions(ChatPermissionConstants.get_aggregate_permissions())
    def post(self, request: Request, application_id: str, chat_id: str, chat_record_id: str):
        # 对话端只能续传当前对话用户在该应用下的会话记录
        if not ChatRecord.objects.filter(
            id=chat_record_id,
            chat_id=chat_id,
            chat__application_id=application_id,
            chat__chat_user_id=str(request.user.id),
        ).exists():
            raise AppApiException(500, _("Conversation does not exist"))
        return ResumeSerializers(data={"chat_id": chat_id, "chat_record_id": chat_record_id}).resume(request)


class CaptchaView(APIView):
    @extend_schema(
        methods=["GET"],
        summary=_("Get Chat captcha"),
        description=_("Get Chat captcha"),
        operation_id=_("V3 Get Chat captcha"),  # type: ignore
        tags=[_("V3 Chat")],  # type: ignore
        responses=CaptchaAPI.get_response(),
    )
    def get(self, request: Request):
        username = request.query_params.get("username", None)
        access_token = request.query_params.get("accessToken")
        if access_token:
            return result.success(CaptchaSerializer().chat_generate(username, "chat", access_token))
        return result.success(CaptchaSerializer().portal_generate(username))


class SpeechToText(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        description=_("speech to text"),
        summary=_("speech to text"),
        operation_id=_("V3 speech to text"),  # type: ignore
        request=SpeechToTextAPI.get_request(),
        responses=SpeechToTextAPI.get_response(),
        tags=[_("V3 Chat")],  # type: ignore
    )
    @has_permissions(ChatPermissionConstants.get_aggregate_permissions())
    def post(self, request: Request, application_id: str):
        return result.success(
            SpeechToTextSerializers(data={"application_id": application_id}).speech_to_text(
                {"file": request.FILES.get("file")}
            )
        )


class TextToSpeech(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        description=_("text to speech"),
        summary=_("text to speech"),
        operation_id=_("V3 text to speech"),  # type: ignore
        request=TextToSpeechAPI.get_request(),
        responses=TextToSpeechAPI.get_response(),
        tags=[_("V3 Chat")],  # type: ignore
    )
    @has_permissions(ChatPermissionConstants.get_aggregate_permissions())
    def post(self, request: Request, application_id: str):
        byte_data = TextToSpeechSerializers(data={"application_id": application_id}).text_to_speech(request.data)
        return HttpResponse(
            byte_data,
            status=200,
            headers={"Content-Type": "audio/mp3", "Content-Disposition": 'attachment; filename="abc.mp3"'},
        )


class UploadFile(APIView):
    authentication_classes = [ChatTokenAuth]
    parser_classes = [MultiPartParser]

    @extend_schema(
        methods=["POST"],
        description=_("Upload files"),
        summary=_("Upload files"),
        operation_id=_("V3 Upload files"),  # type: ignore
        request=TextToSpeechAPI.get_request(),
        responses=TextToSpeechAPI.get_response(),
        tags=[_("V3 Application")],  # type: ignore
    )
    def post(self, request: Request, chat_id: str):
        files = request.FILES.getlist("file")
        file_ids = []
        meta = {}
        for file in files:
            file_url = FileSerializer(
                data={
                    "file": file,
                    "meta": meta,
                    "source_id": chat_id,
                    "source_type": FileSourceType.CHAT,
                }
            ).upload(request.user.id)
            file_ids.append({"name": file.name, "url": file_url, "file_id": file_url.split("/")[-1]})
        return result.success(file_ids)


class ResetCurrentUserPasswordView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        summary=_("Modify current user password"),
        description=_("Modify current user password"),
        operation_id=_("V3 Modify current user password"),  # type: ignore
        tags=[_("V3 Chat User")],  # type: ignore
        request=ResetPasswordAPI.get_request(),
        responses=DefaultModelResponse.get_response(),
    )
    @log(
        menu="Chat User",
        operate="Modify current user password",
        get_operation_object=lambda r, k: {"name": r.user.username},
        get_details=get_re_password_details,
    )
    def post(self, request: Request):
        request_data = request.data
        encrypted_data = request_data.get("encryptedData", "")
        if encrypted_data:
            try:
                decrypted_raw = decrypt(encrypted_data)
                # decrypt 可能返回非 JSON 字符串，防护解析异常
                decrypted_data = json.loads(decrypted_raw) if decrypted_raw else {}
                if isinstance(decrypted_data, dict):
                    request_data = decrypted_data
            except Exception:
                raise AppApiException(500, _("Invalid encrypted data"))
        serializer_obj = RePasswordSerializer(data=request_data)
        if serializer_obj.reset_password(request.user.id, request.user.kwargs.get("source")):
            # 校验令牌时比对密码，旧会话（含其他设备）已全部失效；这里一并清掉当前会话
            version, get_key = Cache_Version.CHAT_USER_TOKEN.value
            auth = request.META.get("HTTP_AUTHORIZATION")
            cache.delete(get_key(token=auth[7:]), version=version)
            return clear_file_auth_cookie(request, result.success(True), request.query_params.get("accessToken"))
        return result.error(_("Failed to change password"))


class ChatUserProfileView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["GET"],
        summary=_("Get current user information"),
        description=_("Get current user information"),
        operation_id=_("V3 Get current user information"),  # type: ignore
        tags=[_("V3 Chat User")],  # type: ignore
        responses={
            200: UserProfileAPI.get_response(),
            401: OpenApiResponse(
                response=ResultStringSerializer,
                description=_("Authentication required"),
            ),
        },
    )
    def get(self, request: Request):
        response = result.success(
            ChatUserProfileSerializer().profile(
                request.user.profile,
                source=request.user.kwargs.get("source"),
            )
        )
        # 每次加载对话页都会调用本接口，按当前令牌重新写入文件凭证 cookie，避免令牌仍有效而 cookie 已过期
        path = get_file_auth_cookie_path_by_principal(request.user)
        token = get_request_token(request)
        if path and token:
            set_file_auth_cookie(request, response, token, path)
        return response


class ChatUserLanguageView(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        summary=_("Switch current user language"),
        description=_("Switch current user language"),
        operation_id=_("V3 Switch current user language"),  # type: ignore
        tags=[_("V3 Chat User")],  # type: ignore
        request=ChatUserLanguageSerializer,
        responses=DefaultResultSerializer,
    )
    @log(
        menu="Chat User",
        operate="Switch current user language",
        get_operation_object=lambda r, k: {"name": r.user.profile.username},
    )
    def post(self, request: Request):
        return result.success(ChatUserLanguageSerializer(data=request.data).switch(request.user.id))


def get_chat_user_cookie_path(access_token):
    """对话用户写入文件凭证 cookie 的路径；登录、匿名认证写入与退出登录删除使用同一路径。"""
    return get_chat_file_auth_cookie_path(access_token)


def get_file_auth_cookie_path_by_principal(principal):
    """
    按令牌所属场景推算文件凭证 cookie 的路径：令牌带 application_id 时为该应用的 accessToken 路径，否则为门户路径。
    应用没有 accessToken 时返回 None，不写入。
    """
    application_id = (getattr(principal, "kwargs", None) or {}).get("application_id")
    if not application_id:
        return get_chat_user_cookie_path(None)
    access_token = (
        ApplicationAccessToken.objects.filter(application_id=application_id)
        .values_list("access_token", flat=True)
        .first()
    )
    return get_chat_user_cookie_path(access_token) if access_token else None


def clear_file_auth_cookie(request: Request, response: HttpResponse, access_token):
    """删除对话用户写入的文件凭证 cookie；该 cookie 为 HttpOnly，前端无法自行清除。"""
    return delete_file_auth_cookie(request, response, get_chat_user_cookie_path(access_token))


class BaseAuthView(APIView):
    def create_token_and_cache(self, user, access_token, operate):
        application_id = None
        workspace_id = "default"
        status = 500
        try:
            if access_token:
                ChatUserAccessTokenSerializer.create_token_and_cache(access_token, user)
                application_access_token = (
                    ApplicationAccessToken.objects.filter(access_token=access_token, is_active=True)
                    .select_related("application")
                    .first()
                )
                if application_access_token:
                    application_id = application_access_token.application_id
                    workspace_id = application_access_token.application.workspace_id
            token = ChatToken(
                str(user.id),
                AuthenticationType.CHAT_USER,
                str(operate),
                application_id=str(application_id) if application_id else None,
            ).to_token()
            version, get_key = Cache_Version.CHAT_USER_TOKEN.value
            cache.set(get_key(token), user, timeout=CONFIG.get_session_timeout(), version=version)
            status = 200
            return token
        finally:
            record_log(
                menu="Chat User/login",
                operate="Log in",
                request=self.request,
                user={"username": user.username},
                status=status,
                operation_object={"name": user.username},
                workspace_id=workspace_id,
            )

    @classmethod
    def generate(self, request, token: str, response: HttpResponse, path: str | None = None):
        return set_file_auth_cookie(request, response, token, path or CONFIG.get_chat_path())


class LocalLoginView(BaseAuthView):
    @extend_schema(
        methods=["POST"],
        description=_("Log in"),
        summary=_("Log in"),
        operation_id=_("V3 Log in"),  # type: ignore
        tags=[_("V3 Chat User/login")],  # type: ignore
        request=LoginAPI.get_request(),
        responses=LoginAPI.get_response(),
    )
    def post(self, request: Request):
        access_token = request.query_params.get("accessToken")
        user = ChatUserAccessTokenV3Serializer.local_login(request.data, access_token)
        token = self.create_token_and_cache(user, access_token, Operate.LOCAL)
        response = result.success({"token": token})
        return self.generate(request, token, response, path=get_chat_user_cookie_path(access_token))


class Logout(APIView):
    authentication_classes = [ChatTokenAuth]

    @extend_schema(
        methods=["POST"],
        summary=_("Sign out"),
        description=_("Sign out"),
        operation_id=_("V3 Sign out"),  # type: ignore
        tags=[_("V3 Chat User")],  # type: ignore
        responses=DefaultModelResponse.get_response(),
    )
    @log(menu="Chat User/logout", operate="Sign out", get_operation_object=lambda r, k: {"name": r.user.username})
    def post(self, request: Request):
        version, get_key = Cache_Version.CHAT_USER_TOKEN.value
        auth = request.META.get("HTTP_AUTHORIZATION")
        cache.delete(get_key(token=auth[7:]), version=version)
        return clear_file_auth_cookie(request, result.success(True), request.query_params.get("accessToken"))
