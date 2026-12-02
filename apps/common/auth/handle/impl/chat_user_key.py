# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： chat_user_key.py
@date：2025/10/29 11:30
@desc: 对话用户api key认证
"""

from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _

from application.models import ChatUserType
from common.auth.handle.auth_base_handle import AuthBaseHandle
from common.auth.handle.impl.chat_user_token import get_auth
from common.auth.struct.auth import Principal
from common.exception.app_exception import AppAuthenticationFailed
from portal.models import get_portal_setting
from system_manage.models import ChatUser, ChatUserApiKey


class ChatUserKey(AuthBaseHandle):
    def handle(self, request, token: str, get_token_details):
        chat_user_api_key = QuerySet(ChatUserApiKey).filter(secret_key=token).first()
        if chat_user_api_key is None:
            raise AppAuthenticationFailed(500, _("Secret key is invalid"))
        if not chat_user_api_key.is_active:
            raise AppAuthenticationFailed(500, _("Secret key is invalid"))
        chat_user = QuerySet(ChatUser).filter(id=chat_user_api_key.user_id).first()
        if chat_user is None or not chat_user.is_active:
            raise AppAuthenticationFailed(500, _("Secret key is invalid"))
        # 门户「智能体后端 API 访问」开关控制对话用户 API Key 的全部对话接口（含应用 MCP），知识库检索由独立开关控制
        if not get_portal_setting("enable_api"):
            raise AppAuthenticationFailed(500, _("API service is disabled"))
        # API Key 不区分登录方式：可以访问授权给该用户（含所属用户组）的全部应用
        auth = get_auth(chat_user.source, chat_user.id, None, check_login_type=False)
        return Principal(str(chat_user.id), ChatUserType.CHAT_USER, profile=chat_user, check_login_type=False), auth

    def support(self, request, token: str, get_token_details):
        return str(token).startswith("chat-")
