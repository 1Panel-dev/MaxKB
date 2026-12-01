import json

from django.core.cache import cache
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.models import ApplicationAccessToken
from common.constants.cache_version import Cache_Version
from common.exception.app_exception import AppApiException
from common.utils.common import password_encrypt
from common.utils.common import password_verify, needs_password_upgrade
from common.utils.rsa_util import decrypt
from system_manage.models import (
    ChatUser,
)
from system_manage.services.chat_user_authorization import ensure_application_chat_user_authorized
from users.serializers.login import LoginRequest

system_version, system_get_key = Cache_Version.SYSTEM.value


class ChatUserAccessTokenSerializer(serializers.Serializer):
    @staticmethod
    def create_token_and_cache(access_token, user, login_type=None):
        application_access_token = ApplicationAccessToken.objects.filter(access_token=access_token).first()

        if not application_access_token:
            raise AppApiException(1005, _("Invalid access token"))

        application_id = application_access_token.application_id
        # 如果不需要认证就直接
        if not application_access_token.authentication:
            return
        ensure_application_chat_user_authorized(application_id, user.id, login_type=login_type)

    @staticmethod
    def get_auth_setting(access_token):
        auth_setting = {}
        application_access_token = ApplicationAccessToken.objects.filter(access_token=access_token).first()

        if not application_access_token:
            raise AppApiException(1005, _("Invalid access token"))
        if application_access_token:
            auth_setting = application_access_token.authentication_value

        return auth_setting

    @staticmethod
    def local_login(instance, access_token):
        username = instance.get("username", "")
        encryptedData = instance.get("encryptedData", "")
        if encryptedData:
            json_data = json.loads(decrypt(encryptedData))
            instance.update(json_data)
        try:
            LoginRequest(data=instance).is_valid(raise_exception=True)
        except Exception as e:
            raise e
        auth_setting = ChatUserAccessTokenSerializer.get_auth_setting(access_token)

        max_attempts = auth_setting.get("max_attempts", 1)
        password = instance.get("password")
        captcha = instance.get("captcha", "")

        # 判断是否需要验证码
        need_captcha = True
        if max_attempts == -1:
            need_captcha = False
        elif max_attempts > 0:
            fail_count = cache.get(system_get_key(f"chat_{access_token}_{username}"), version=system_version) or 0
            need_captcha = fail_count >= max_attempts

        if need_captcha:
            ChatUserAccessTokenSerializer._validate_captcha(username, captcha, access_token)

        user = ChatUser.objects.filter(username=username).first()

        if not user or not password_verify(password, user.password):
            record_login_fail(access_token, username)
            raise AppApiException(500, _("The username or password is incorrect"))

        if needs_password_upgrade(user.password):
            user.password = password_encrypt(password)
            user.save(update_fields=["password"])
        if not user.is_active:
            raise AppApiException(1005, _("The user has been disabled, please contact the administrator!"))
        cache.delete(system_get_key(f"chat_{access_token}_{username}"), version=system_version)
        return user

    @staticmethod
    def _validate_captcha(username: str, captcha: str, access_token: str) -> None:
        """验证验证码（一次性消费）"""
        if not captcha:
            raise AppApiException(1005, _("Captcha is required"))

        captcha_key = Cache_Version.CAPTCHA.get_key(captcha=f"chat_{access_token}_{username}")
        captcha_cache = cache.get(captcha_key, version=Cache_Version.CAPTCHA.get_version())

        if captcha_cache is None or captcha.lower() != captcha_cache:
            # 校验失败也计入失败计数，防止"识别-试错"循环绕过验证码
            record_login_fail(access_token, username)
            raise AppApiException(1005, _("Captcha code error or expiration"))

        # 校验通过即销毁，保证验证码一次性使用
        cache.delete(captcha_key, version=Cache_Version.CAPTCHA.get_version())


def record_login_fail(access_token: str, username: str, expire: int = 600):
    """记录登录失败次数（原子递增）"""
    if not username:
        return
    fail_key = system_get_key(f"chat_{access_token}_{username}")
    try:
        cache.incr(fail_key, 1, version=system_version)
    except ValueError:
        cache.set(fail_key, 1, timeout=expire, version=system_version)
