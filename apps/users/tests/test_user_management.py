from types import SimpleNamespace
from unittest.mock import patch

from django.core import signing
from django.test import SimpleTestCase, TestCase

from common.exception.app_exception import AppApiException
from common.utils.common import password_encrypt, password_verify
from users.models import User
from users.models.user_group import SystemUserGroup, SystemUserGroupRelation
from users.serializers.login import LoginSerializer
from users.serializers.user import RePasswordSerializer, ResetCurrentUserPassword, UserManageSerializer


class CurrentUserPasswordChangeTests(TestCase):
    def setUp(self):
        self.password = "Current@123"
        self.encrypted_password = password_encrypt(self.password)
        self.user = User.objects.create(
            username="current-user",
            nick_name="Current User",
            email="current-user@example.com",
            password=self.encrypted_password,
            role="USER",
            source="LOCAL",
        )

    def test_rejects_new_password_same_as_default_password(self):
        default_password = "Default@123"
        serializer = ResetCurrentUserPassword(data={"password": default_password, "re_password": default_password})

        with patch("users.serializers.user.CONFIG.get", return_value=default_password):
            with self.assertRaises(AppApiException) as context:
                serializer.reset_password(self.user.id)

        self.user.refresh_from_db()
        self.assertEqual(self.user.password, self.encrypted_password)
        self.assertEqual(context.exception.code, 1010)


class UserManagementGroupPreservationTests(TestCase):
    def test_status_and_password_changes_preserve_user_groups(self):
        user = User.objects.create(
            username="system-user",
            nick_name="System User",
            password="encrypted-password",
            role="USER",
            source="LOCAL",
        )
        group = SystemUserGroup.objects.create(name="system-user-group", workspace_id="default")
        SystemUserGroupRelation.objects.create(user=user, group=group)
        operate = UserManageSerializer.Operate(data={"id": user.id})

        operate.edit({"is_active": False}, user.id, with_valid=True)
        operate.edit({"is_active": True}, user.id, with_valid=True)
        operate.re_password({"password": "Password1!", "re_password": "Password1!"}, with_valid=True)

        self.assertTrue(SystemUserGroupRelation.objects.filter(user=user, group=group).exists())


class ThirdPartyUserPasswordTests(TestCase):
    def setUp(self):
        self.password = "Password1!"
        self.encrypted_password = password_encrypt(self.password)
        self.user = User.objects.create(
            username="third-party-user",
            nick_name="Third Party User",
            email="third-party-user@example.com",
            password=self.encrypted_password,
            role="USER",
            source="lark",
        )

    def test_user_management_password_change_rejects_third_party_user(self):
        operate = UserManageSerializer.Operate(data={"id": self.user.id})

        with self.assertRaises(AppApiException):
            operate.re_password({"password": "Password2!", "re_password": "Password2!"}, with_valid=True)

        self.user.refresh_from_db()
        self.assertEqual(self.user.password, self.encrypted_password)

    def test_current_user_password_change_rejects_third_party_user(self):
        serializer = ResetCurrentUserPassword(data={"password": "Password2!", "re_password": "Password2!"})

        with self.assertRaises(AppApiException):
            serializer.reset_password(self.user.id)

        self.user.refresh_from_db()
        self.assertEqual(self.user.password, self.encrypted_password)

    def test_email_password_reset_rejects_third_party_user(self):
        serializer = RePasswordSerializer(
            data={
                "email": self.user.email,
                "code": "123456",
                "password": "Password2!",
                "re_password": "Password2!",
            }
        )

        with patch("users.serializers.user.check_verify_code_attempts", return_value=True):
            with self.assertRaises(AppApiException):
                serializer.reset_password()

        self.user.refresh_from_db()
        self.assertEqual(self.user.password, self.encrypted_password)

    def test_account_login_rejects_third_party_user(self):
        with (
            patch.object(LoginSerializer, "get_auth_setting", return_value={}),
            patch("users.serializers.login.DatabaseModelManage.get_model", return_value=lambda: False),
            patch.object(LoginSerializer, "_is_account_locked", return_value=False),
            patch.object(LoginSerializer, "_need_captcha", return_value=False),
            patch.object(LoginSerializer, "_issue_token", return_value="token"),
        ):
            with self.assertRaises(AppApiException):
                LoginSerializer.login({"username": self.user.username, "password": self.password})

    def test_current_user_password_change_rejects_local_session_for_third_party_user(self):
        serializer = ResetCurrentUserPassword(data={"password": "Password2!", "re_password": "Password2!"})

        with self.assertRaises(AppApiException):
            serializer.reset_password(self.user.id, source="LOCAL")

        self.user.refresh_from_db()
        self.assertEqual(self.user.password, self.encrypted_password)

    def test_current_user_password_change_rejects_third_party_login_source(self):
        local_user = User.objects.create(
            username="local-user-with-sso-session",
            nick_name="Local User",
            email="local-user-with-sso-session@example.com",
            password=self.encrypted_password,
            role="USER",
            source="LOCAL",
        )
        serializer = ResetCurrentUserPassword(data={"password": "Password2!", "re_password": "Password2!"})

        with self.assertRaises(AppApiException):
            serializer.reset_password(local_user.id, source="OIDC")

        local_user.refresh_from_db()
        self.assertEqual(local_user.password, self.encrypted_password)

    def test_current_user_password_change_accepts_local_source_case_insensitively(self):
        local_user = User.objects.create(
            username="local-case-insensitive-user",
            nick_name="Local User",
            email="local-case-insensitive-user@example.com",
            password=self.encrypted_password,
            role="USER",
            source="LOCAL",
        )
        serializer = ResetCurrentUserPassword(data={"password": "Password2!", "re_password": "Password2!"})

        serializer.reset_password(local_user.id, source="local")

        local_user.refresh_from_db()
        self.assertTrue(password_verify("Password2!", local_user.password))


class LoginTokenSourceTests(SimpleTestCase):
    def test_local_login_token_records_local_source(self):
        with (
            patch("users.serializers.login.cache.set"),
            patch("users.serializers.login.CONFIG.get_session_timeout", return_value=3600),
            patch("common.auth.common.get_key", return_value="test-signing-key"),
        ):
            token = LoginSerializer._issue_token(SimpleNamespace(id="user-id"))

        details = signing.loads(token, key="test-signing-key")
        self.assertEqual(details["source"], "LOCAL")
