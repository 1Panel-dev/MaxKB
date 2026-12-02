from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from common.exception.app_exception import AppApiException
from users.serializers.login import LoginSerializer


class ManualLoginRestrictionTests(SimpleTestCase):
    @staticmethod
    def _login(username, login_mode=None, login_methods=None):
        data = {"username": username, "password": "Password1!"}
        if login_mode is not None:
            data["login_mode"] = login_mode

        with (
            patch.object(
                LoginSerializer,
                "get_auth_setting",
                return_value={"login_methods": ["OIDC"] if login_methods is None else login_methods},
            ),
            patch("users.serializers.login.DatabaseModelManage.get_model", return_value=lambda: False),
            patch.object(LoginSerializer, "_is_account_locked", return_value=False),
            patch.object(LoginSerializer, "_need_captcha", return_value=False),
            patch.object(
                LoginSerializer,
                "_authenticate",
                return_value=SimpleNamespace(id="user-id", is_active=True),
            ) as authenticate,
            patch.object(LoginSerializer, "_issue_token", return_value="token"),
            patch("users.serializers.login.cache.delete"),
        ):
            result = LoginSerializer.login(data)

        return result, authenticate

    def test_non_manual_login_rejects_admin_when_local_is_disabled(self):
        with self.assertRaises(AppApiException):
            self._login("admin")

    def test_non_manual_login_rejects_regular_user_when_local_is_disabled(self):
        with self.assertRaises(AppApiException):
            self._login("regular-user")

    def test_manual_login_allows_admin_when_local_is_disabled(self):
        response, authenticate = self._login("admin", login_mode="manual")

        self.assertEqual(response, {"token": "token"})
        authenticate.assert_called_once()

    def test_manual_login_rejects_regular_user_when_local_is_disabled(self):
        with self.assertRaises(AppApiException):
            self._login("regular-user", login_mode="manual")

    def test_manual_login_allows_regular_user_when_local_is_enabled(self):
        response, authenticate = self._login(
            "regular-user",
            login_mode="manual",
            login_methods=["LOCAL", "OIDC"],
        )

        self.assertEqual(response, {"token": "token"})
        authenticate.assert_called_once()

    def test_empty_login_methods_defaults_to_local_login(self):
        response, authenticate = self._login("regular-user", login_methods={})

        self.assertEqual(response, {"token": "token"})
        authenticate.assert_called_once()
