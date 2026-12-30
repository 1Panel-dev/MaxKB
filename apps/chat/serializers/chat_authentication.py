# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： ChatAuthentication.py
@date：2025/6/6 13:48
@desc:
"""

import uuid_utils.compat as uuid
from django.core.cache import cache
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.models import ApplicationAccessToken, Application, ApplicationVersion
from common.auth.common import ChatToken, parse_token
from common.auth.constants.operate_constants import Operate
from common.auth.constants.permission_constants import is_ee
from common.constants.authentication_type import AuthenticationType
from common.constants.cache_version import Cache_Version
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.exception.app_exception import NotFound404, AppUnauthorizedFailed, AppApiException
from common.utils.rsa_util import get_key_pair_by_sql
from maxkb import settings
from maxkb.settings import edition
from portal.models import Portal


def _is_license_valid():
    """判断当前 license 是否有效；专业版、企业版据此展示授权相关能力。"""
    license_validator = DatabaseModelManage.get_model("license_is_valid") or (lambda: False)
    return bool(license_validator())


class AnonymousAuthenticationSerializer(serializers.Serializer):
    access_token = serializers.CharField(required=False, label=_("access_token"))

    def auth(self, request):
        self.is_valid(raise_exception=True)
        token = request.META.get("HTTP_AUTHORIZATION")
        token_details = None
        try:
            # 校验token
            if token is not None:
                token_details = parse_token(token[7:])
        except Exception:
            pass
        # 只沿用匿名 token 的对话用户，保留访客历史；登录态 token 会话失效后才会进入此处，不得沿用已认证的用户
        is_anonymous_token = (
            isinstance(token_details, ChatToken)
            and token_details.type == AuthenticationType.CHAT_USER.value
            and token_details.login_type == Operate.ANNOTATION_AUTH.value
        )
        chat_user_id = token_details.id if is_anonymous_token else str(uuid.uuid7())
        _type = AuthenticationType.CHAT_USER

        access_token = self.data.get("access_token")
        if access_token:
            application_access_token = QuerySet(ApplicationAccessToken).filter(access_token=access_token).first()
            if application_access_token is None or not application_access_token.is_active:
                raise AppApiException(500, _("Invalid application_id"))
            application_id = str(application_access_token.application_id)
            return ChatToken(
                chat_user_id, _type, str(Operate.ANNOTATION_AUTH), application_id=application_id
            ).to_token()
        return ChatToken(chat_user_id, _type, str(Operate.ANNOTATION_AUTH)).to_token()


class ChatAuthProfileSerializer(serializers.Serializer):
    access_token = serializers.CharField(required=True, label=_("access_token"))

    def profile(self):
        self.is_valid(raise_exception=True)
        access_token = self.data.get("access_token")
        application_access_token = QuerySet(ApplicationAccessToken).filter(access_token=access_token).first()
        if application_access_token is None:
            raise NotFound404(404, _("Invalid access_token"))
        if not application_access_token.is_active:
            raise NotFound404(404, _("Invalid access_token"))
        login_value = application_access_token.authentication_value.get("login_value", [])
        chat_platform = DatabaseModelManage.get_model("chat_platform")
        if chat_platform is not None:
            available_types = {
                "LOCAL",
                *QuerySet(chat_platform).filter(is_active=True, is_valid=True).values_list("auth_type", flat=True),
            }
            login_value = [value for value in login_value if value in available_types]
        configured_login_value = list(login_value)
        if not application_access_token.authentication:
            if "LOCAL" not in login_value:
                login_value.insert(0, "LOCAL")
        else:
            if settings.edition == "CE":
                login_value = ["LOCAL"]

        application_setting_model = DatabaseModelManage.get_model("application_setting")
        application_setting = None
        if application_setting_model is not None:
            application_setting = (
                QuerySet(application_setting_model)
                .filter(application_id=application_access_token.application_id)
                .first()
            )
        return {
            "max_attempts": application_access_token.authentication_value.get("max_attempts", 1),
            "enable_auth": application_access_token.authentication,
            "login_value": login_value,
            "configured_login_value": configured_login_value,
            "default_value": application_access_token.authentication_value.get("default_value"),
            "rsa_key": get_key_pair_by_sql().get("key"),
            "custom_theme": application_setting.custom_theme
            if application_setting
            else {"theme_color": "", "header_font_color": ""},
            "logo": application_access_token.application.icon,
            "edition": edition,
            "license_is_valid": _is_license_valid(),
            "meta": {
                "application_name": application_access_token.application.name,
                "application_id": str(application_access_token.application_id),
                "is_publish": application_access_token.application.is_publish,
            },
        }


keys_mapping = {"theme": "theme_color"}


class PortalAuthProfileSerializer(serializers.Serializer):
    @staticmethod
    def profile():
        portal = Portal.objects.first()
        auth_setting = DatabaseModelManage.get_model("auth_setting")
        result = {}
        if auth_setting is not None:
            system_params = QuerySet(auth_setting).filter(param_key__in=keys_mapping.keys())
            result["custom_theme"] = {keys_mapping[sp.param_key]: sp.param_value for sp in system_params}
        else:
            result["custom_theme"] = {"theme_color": ""}
        if portal is None:
            return {
                **{
                    "max_attempts": 1,
                    "enable_auth": False,
                    "login_value": ["LOCAL"],
                    "default_value": "LOCAL",
                    "rsa_key": get_key_pair_by_sql().get("key"),
                    "meta": {"portal_name": ""},
                    "logo": "./favicon.ico",
                    "edition": edition,
                    "license_is_valid": _is_license_valid(),
                    "language": "zh-CN",
                },
                **result,
            }
        if not portal.enable_public_access:
            raise NotFound404(404, _("Invalid access_token"))
        auth_config = portal.auth_config
        return {
            **{
                "max_attempts": auth_config.get("max_attempts", 1),
                "enable_auth": False,
                "login_value": auth_config.get("login_value", []),
                "default_value": auth_config.get("type", "LOCAL"),
                "rsa_key": get_key_pair_by_sql().get("key"),
                "meta": {"portal_name": portal.name},
                "logo": portal.logo or "./favicon.ico",
                "edition": edition,
                "license_is_valid": _is_license_valid(),
                "language": "zh-CN",
            },
            **result,
        }


class ApplicationProfileSerializer(serializers.Serializer):
    application_id = serializers.UUIDField(required=True, label=_("Application ID"))

    @staticmethod
    def reset_application(application, application_version):
        update_field_dict = {
            "application_name": "name",
            "desc": "desc",
            "prologue": "prologue",
            "dialogue_number": "dialogue_number",
            "user_id": "user_id",
            "model_id": "model_id",
            "knowledge_setting": "knowledge_setting",
            "model_setting": "model_setting",
            "model_params_setting": "model_params_setting",
            "tts_model_params_setting": "tts_model_params_setting",
            "problem_optimization": "problem_optimization",
            "work_flow": "work_flow",
            "problem_optimization_prompt": "problem_optimization_prompt",
            "tts_model_id": "tts_model_id",
            "stt_model_id": "stt_model_id",
            "tts_model_enable": "tts_model_enable",
            "stt_model_enable": "stt_model_enable",
            "tts_type": "tts_type",
            "tts_autoplay": "tts_autoplay",
            "stt_autosend": "stt_autosend",
            "file_upload_enable": "file_upload_enable",
            "file_upload_setting": "file_upload_setting",
        }
        for version_field, app_field in update_field_dict.items():
            _v = getattr(application_version, version_field)
            setattr(application, app_field, _v)

    def profile(self, with_valid=True):
        if with_valid:
            self.is_valid()
        application_id = self.data.get("application_id")
        application = QuerySet(Application).get(id=application_id)
        application_access_token = QuerySet(ApplicationAccessToken).filter(application_id=application.id).first()
        if application_access_token is None:
            raise AppUnauthorizedFailed(500, _("Illegal User"))
        application_setting_model = DatabaseModelManage.get_model("application_setting")
        application_version = (
            QuerySet(ApplicationVersion).filter(application_id=application.id).order_by("-create_time").first()
        )
        if application_version is not None:
            self.reset_application(application, application_version)
        license_is_valid = cache.get(
            Cache_Version.SYSTEM.get_key(key="license_is_valid"), version=Cache_Version.SYSTEM.get_version()
        )
        application_setting_dict = {}
        if application_setting_model is not None and license_is_valid:
            application_setting = (
                QuerySet(application_setting_model)
                .filter(application_id=application_access_token.application_id)
                .first()
            )
            if application_setting is not None:
                custom_theme = getattr(application_setting, "custom_theme", {})
                float_location = getattr(application_setting, "float_location", {})
                if not custom_theme:
                    application_setting.custom_theme = {"theme_color": "", "header_font_color": ""}
                if not float_location:
                    application_setting.float_location = {
                        "x": {"type": "", "value": ""},
                        "y": {"type": "", "value": ""},
                    }
                application_setting_dict = {
                    "show_source": application_access_token.show_source,
                    "show_history": application_setting.show_history,
                    "draggable": application_setting.draggable,
                    "show_guide": application_setting.show_guide,
                    "avatar": application_setting.avatar,
                    "show_avatar": application_setting.show_avatar,
                    "float_icon": application_setting.float_icon,
                    "disclaimer": application_setting.disclaimer,
                    "disclaimer_value": application_setting.disclaimer_value,
                    "custom_theme": application_setting.custom_theme,
                    "user_avatar": application_setting.user_avatar,
                    "show_user_avatar": application_setting.show_user_avatar,
                    "show_share": application_setting.show_share,
                    "float_location": application_setting.float_location,
                    "chat_background": application_setting.chat_background,
                }
        base_node = [
            node for node in ((application.work_flow or {}).get("nodes", []) or []) if node.get("id") == "base-node"
        ]
        return {
            "id": application.id,
            "name": application.name,
            "desc": application.desc,
            "prologue": application.prologue,
            "icon": application.icon,
            "type": application.type,
            "dialogue_number": application.dialogue_number,
            "problem_optimization": application.problem_optimization,
            "stt_model_id": application.stt_model_id,
            "tts_model_id": application.tts_model_id,
            "stt_model_enable": application.stt_model_enable,
            "tts_model_enable": application.tts_model_enable,
            "tts_type": application.tts_type,
            "tts_autoplay": application.tts_autoplay,
            "stt_autosend": application.stt_autosend,
            "file_upload_enable": application.file_upload_enable,
            "file_upload_setting": application.file_upload_setting,
            "work_flow": {"nodes": base_node} if base_node else None,
            "show_source": application_access_token.show_source,
            "show_exec": application_access_token.show_exec,
            "show_share": True,
            **application_setting_dict,
        }
