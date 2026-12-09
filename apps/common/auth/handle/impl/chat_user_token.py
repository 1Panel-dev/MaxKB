# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： chat_anonymous_user_token.py
@date：2025/6/6 15:08
@desc:
"""

from functools import reduce

from django.core.cache import cache
from django.db.models import QuerySet, Q
from django.utils.translation import gettext_lazy as _

from application.models import ApplicationAccessToken, ChatUserType
from common.auth.constants.chat_permission_constants import ChatPermissionConstants, CHAT_PERMISSION_STR_MAP
from common.auth.constants.group_constants import Group
from common.auth.constants.operate_constants import Operate
from common.auth.handle.auth_base_handle import AuthBaseHandle
from common.auth.struct.auth import Principal, Auth
from common.constants.authentication_type import AuthenticationType
from common.constants.cache_version import Cache_Version
from common.exception.app_exception import AppAuthenticationFailed, AppUnauthorizedFailed
from maxkb.const import CONFIG
from system_manage.models import (
    ResourceChatUserGroupAuthorize,
    ResourceType,
    ResourceChatUserAuthorize,
    UserGroupRelation,
    ChatUser,
)

login_type_list = [
    Operate.LOCAL.value,
    Operate.CAS.value,
    Operate.DINGTALK.value,
    Operate.WECOM.value,
    Operate.LARK.value,
    Operate.OIDC.value,
    Operate.LDAP.value,
    Operate.OAUTH2.value,
]


def is_login_session(login_type):
    """登录方式签发的令牌对应服务端会话；匿名令牌只标识访客身份，不受会话约束。"""
    return bool(login_type) and login_type.upper() in login_type_list


def validate_chat_user_session(token, chat_user):
    """登录态令牌必须存在服务端会话，退出登录、过期、修改密码或停用用户后立即失效。"""
    version, get_key = Cache_Version.CHAT_USER_TOKEN.value
    key = get_key(token)
    session_user = cache.get(key, version=version)
    if session_user is None:
        raise AppAuthenticationFailed(1002, _("Login expired"))
    if chat_user is None or not chat_user.is_active or getattr(session_user, "password", None) != chat_user.password:
        raise AppAuthenticationFailed(1002, _("Authentication information is incorrect"))
    cache.touch(key, timeout=CONFIG.get_session_timeout(), version=version)


def get_auth(login_type, user_id, application_id, check_login_type=True):
    """
    计算对话用户的应用权限。
    check_login_type=True（登录会话）：登录认证应用需要应用的登录方式包含当前登录方式，且用户/用户组被授权；
    check_login_type=False（对话用户 API Key）：不校验登录方式，只要用户/用户组被授权即可访问。
    """
    application_access_token_list = QuerySet(ApplicationAccessToken).filter(is_active=True)
    # 匿名应用所有人都可以访问；登录用户额外可以访问已授权的登录认证应用（匿名 OR 登录授权）
    access_condition = Q(authentication=False)

    if not check_login_type or login_type_list.__contains__(login_type.upper()):
        user_group_ids = (
            QuerySet(UserGroupRelation)
            .filter(
                user_id=user_id,
            )
            .values_list("group_id", flat=True)
        )

        group_qs = (
            QuerySet(ResourceChatUserGroupAuthorize)
            .filter(
                resource_type=ResourceType.APPLICATION,
                is_auth=True,
                user_group_id__in=user_group_ids,
            )
            .values_list("resource_id", flat=True)
        )

        user_qs = (
            QuerySet(ResourceChatUserAuthorize)
            .filter(
                resource_type=ResourceType.APPLICATION,
                is_auth=True,
                user_id=user_id,
            )
            .values_list("resource_id", flat=True)
        )
        login_condition = (
            Q(authentication=True)
            & Q(authentication_value__type="login")
            & (Q(application_id__in=group_qs) | Q(application_id__in=user_qs))
        )
        if check_login_type:
            login_condition &= Q(authentication_value__login_value__contains=login_type)
        access_condition |= login_condition
    application_access_token_list = application_access_token_list.filter(access_condition)
    if application_id:
        application_access_token_list = application_access_token_list.filter(application_id=application_id)
    permissions = {}
    for application_access_token in application_access_token_list:
        permission_list = []
        if application_access_token.authentication:
            authentication_value = application_access_token.authentication_value
            if authentication_value.get("type") == "login":
                login_value = authentication_value.get("login_value") or []
                for _value in login_value:
                    permission_str = f"{Group.CHAT_USER}:{_value.upper()}"
                    permission = CHAT_PERMISSION_STR_MAP.get(permission_str)
                    if permission:
                        permission_list.append(permission.value)

        else:
            permission_list.append(ChatPermissionConstants.CHAT_USER_ANONYMOUS.value)
        k = f"{Group.CHAT_USER}:r:{application_access_token.application_id}"
        permissions[k] = reduce(lambda x, y: x | y, [p.bit() for p in permission_list], 0)
    return Auth(set(), permissions)


class ChatUserToken(AuthBaseHandle):
    def support(self, request, token: str, get_token_details):
        token_details = get_token_details()
        if token_details is None:
            return False
        return token_details.get("type") == AuthenticationType.CHAT_USER.value

    def handle(self, request, token: str, get_token_details):
        auth_details = get_token_details()
        login_type = auth_details.get("login_type")
        source = auth_details.get("source") or login_type
        user_id = auth_details.get("id")
        application_id = (auth_details.get("kwargs") or {}).get("application_id")
        _type = (
            ChatUserType.CHAT_USER if login_type_list.__contains__(login_type.upper()) else ChatUserType.ANONYMOUS_USER
        )
        chat_user = None
        if _type == AuthenticationType.CHAT_USER.value:
            chat_user = QuerySet(ChatUser).filter(id=user_id).first()
            if not chat_user:
                raise AppAuthenticationFailed(1002, _("Authentication information is incorrect! illegal user"))
            validate_chat_user_session(token, chat_user)
        auth = get_auth(login_type, user_id, application_id)
        if application_id:
            # 指定了 application_id（v2 流程）时，直接校验该应用是否有权限，无权限直接抛错，
            # 避免返回一个空权限的 Principal 造成静默失败。
            if not auth.permissions.get(f"{Group.CHAT_USER}:r:{application_id}"):
                raise AppUnauthorizedFailed(403, _("No permission to access"))
            return Principal(
                user_id, _type, application_id=application_id, profile=chat_user, source=source, login_type=login_type
            ), auth
        return Principal(user_id, _type, profile=chat_user, source=source, login_type=login_type), auth
