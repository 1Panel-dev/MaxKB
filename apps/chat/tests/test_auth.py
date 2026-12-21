from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.core import signing
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from application.models import Application, ApplicationAccessToken, ApplicationFolder
from application.serializers.application_access_token import AccessTokenSerializer
from chat.serializers.chat_authentication import ChatAuthProfileSerializer
from chat.views.v3.chat import (
    AnonymousAuthentication,
    BaseAuthView,
    ChatUserProfileView,
    FILE_AUTH_COOKIE,
    Logout,
    get_chat_user_cookie_path,
)
from common.auth.constants.operate_constants import Operate
from common.exception.app_exception import AppApiException
from system_manage.models import (
    ChatUser,
    ResourceChatUserAuthorize,
    ResourceChatUserGroupAuthorize,
    ResourceType,
    UserGroup,
    UserGroupRelation,
)
from system_manage.serializers.chat_user_serializer import ChatUserAccessTokenSerializer


class BaseAuthViewTest(SimpleTestCase):
    def setUp(self):
        self.user = SimpleNamespace(id="chat-user-id", username="chat-user")
        self.view = BaseAuthView()
        self.view.request = Mock()

    def test_file_auth_cookie_supports_cross_site_https_login(self):
        request = RequestFactory().post("/chat/api/v3/auth/login", HTTP_X_FORWARDED_PROTO="https")

        response = self.view.generate(request, "chat-token", HttpResponse(), path="/chat/portal")
        cookie = response.cookies[FILE_AUTH_COOKIE]

        self.assertTrue(cookie["secure"])
        self.assertEqual(cookie["samesite"], "None")

    def test_access_token_login_validates_authorization_and_keeps_operate_token(self):
        access_token = "application-access-token"
        application_access_token = SimpleNamespace(
            application_id="application-id",
            application=SimpleNamespace(workspace_id="application-workspace"),
        )

        with (
            patch(
                "chat.views.v3.chat.ChatUserAccessTokenSerializer.create_token_and_cache",
            ) as validate_authorization,
            patch("chat.views.v3.chat.ApplicationAccessToken.objects.filter") as filter_access_token,
            patch("chat.views.v3.chat.cache.set") as cache_set,
            patch("chat.views.v3.chat.record_log") as record_log,
            patch("common.auth.common.get_key", return_value="test-signing-key"),
            patch("chat.views.v3.chat.CONFIG.get_session_timeout", return_value=7200),
        ):
            filter_access_token.return_value.select_related.return_value.first.return_value = application_access_token
            filter_access_token.return_value.values_list.return_value.first.return_value = "application-id"

            token = self.view.create_token_and_cache(self.user, access_token, Operate.OIDC)

        validate_authorization.assert_called_once_with(access_token, self.user)
        self.assertEqual(
            signing.loads(token, key="test-signing-key"),
            {
                "id": self.user.id,
                "type": "CHAT_USER",
                "login_type": "OIDC",
                "source": "OIDC",
                "kwargs": {"application_id": "application-id"},
            },
        )
        cache_set.assert_called_once_with(token, self.user, timeout=7200, version="CHAT_USER_TOKEN")
        record_log.assert_called_once_with(
            menu="Chat User/login",
            operate="Log in",
            request=self.view.request,
            user={"username": "chat-user"},
            status=200,
            operation_object={"name": "chat-user"},
            workspace_id="application-workspace",
        )

    def test_login_without_access_token_records_audit_log(self):
        with (
            patch("chat.views.v3.chat.record_log", create=True) as record_log,
            patch("chat.views.v3.chat.ChatUserAccessTokenSerializer.create_token_and_cache") as validate_authorization,
            patch("chat.views.v3.chat.ApplicationAccessToken.objects.filter") as filter_access_token,
            patch("chat.views.v3.chat.cache.set"),
            patch("common.auth.common.get_key", return_value="test-signing-key"),
        ):
            self.view.create_token_and_cache(self.user, None, Operate.LOCAL)

        validate_authorization.assert_not_called()
        filter_access_token.assert_not_called()
        record_log.assert_called_once_with(
            menu="Chat User/login",
            operate="Log in",
            request=self.view.request,
            user={"username": "chat-user"},
            status=200,
            operation_object={"name": "chat-user"},
            workspace_id="default",
        )

    def test_failed_authorization_records_failed_login_log(self):
        with (
            patch(
                "chat.views.v3.chat.ChatUserAccessTokenSerializer.create_token_and_cache",
                side_effect=AppApiException(1005, "access denied"),
            ),
            patch("chat.views.v3.chat.record_log") as record_log,
            patch("chat.views.v3.chat.cache.set") as cache_set,
        ):
            with self.assertRaises(AppApiException):
                self.view.create_token_and_cache(self.user, "application-access-token", Operate.OIDC)

        cache_set.assert_not_called()
        record_log.assert_called_once_with(
            menu="Chat User/login",
            operate="Log in",
            request=self.view.request,
            user={"username": "chat-user"},
            status=500,
            operation_object={"name": "chat-user"},
            workspace_id="default",
        )


class ChatUserAccessTokenSourceTest(TestCase):
    def setUp(self):
        self.folder = ApplicationFolder.objects.create(id="chat-auth", name="Chat auth")
        self.application = Application.objects.create(name="OIDC application", folder=self.folder)
        ApplicationAccessToken.objects.create(
            application=self.application,
            access_token="application-access-token",
            authentication=True,
            authentication_value={"type": "login", "login_value": ["OIDC"]},
        )
        self.user = ChatUser.objects.create(
            username="existing-oidc-user",
            nick_name="Existing OIDC User",
            password="encrypted-password",
            source="LOCAL",
        )
        self.group = UserGroup.objects.create(name="OIDC users")
        ResourceChatUserAuthorize.objects.create(
            user_group=self.group,
            user=self.user,
            resource_id=self.application.id,
            resource_type=ResourceType.APPLICATION.value,
            is_auth=True,
        )
        self.view = BaseAuthView()
        self.view.request = Mock()

    def test_login_uses_current_operate_when_chat_user_source_is_stale(self):
        with (
            patch("chat.views.v3.chat.cache.set"),
            patch("chat.views.v3.chat.record_log"),
            patch("common.auth.common.get_key", return_value="test-signing-key"),
        ):
            token = self.view.create_token_and_cache(self.user, "application-access-token", Operate.OIDC)

        self.assertEqual(
            signing.loads(token, key="test-signing-key")["login_type"],
            Operate.OIDC.value,
        )

    def test_direct_resource_authorization_allows_login_when_login_value_does_not_match(self):
        ApplicationAccessToken.objects.filter(application=self.application).update(
            authentication_value={"type": "login", "login_value": ["LOCAL"]}
        )

        ChatUserAccessTokenSerializer.create_token_and_cache("application-access-token", self.user)

    def test_user_group_resource_authorization_allows_login_when_login_value_does_not_match(self):
        ResourceChatUserAuthorize.objects.filter(user=self.user, resource_id=self.application.id).delete()
        UserGroupRelation.objects.create(user=self.user, group=self.group)
        ResourceChatUserGroupAuthorize.objects.create(
            user_group=self.group,
            resource_id=self.application.id,
            resource_type=ResourceType.APPLICATION.value,
            is_auth=True,
        )
        ApplicationAccessToken.objects.filter(application=self.application).update(
            authentication_value={"type": "login", "login_value": ["LOCAL"]}
        )

        ChatUserAccessTokenSerializer.create_token_and_cache("application-access-token", self.user)

    def test_login_without_resource_authorization_is_rejected(self):
        ResourceChatUserAuthorize.objects.filter(user=self.user, resource_id=self.application.id).delete()

        with self.assertRaises(AppApiException):
            ChatUserAccessTokenSerializer.create_token_and_cache("application-access-token", self.user)

    def test_login_button_visibility_is_independent_of_authentication(self):
        access = AccessTokenSerializer(data={"application_id": self.application.id})
        self.assertFalse(access.one()["show_login_button"])

        config = access.edit({"authentication": False, "show_login_button": True})
        self.assertTrue(config["show_login_button"])
        with (
            patch("chat.serializers.chat_authentication.DatabaseModelManage.get_model", return_value=None),
            patch("chat.serializers.chat_authentication.get_key_pair_by_sql", return_value={"key": "rsa-key"}),
        ):
            profile = ChatAuthProfileSerializer(data={"access_token": config["access_token"]}).profile()

        self.assertFalse(profile["enable_auth"])
        self.assertTrue(profile["meta"]["show_login_button"])
        self.assertTrue(access.edit({"authentication": True})["authentication"])
        self.assertTrue(access.edit({"authentication": False})["show_login_button"])
        self.assertFalse(access.edit({"show_login_button": False})["show_login_button"])

    def test_auth_profile_returns_configured_default_login_method(self):
        ApplicationAccessToken.objects.filter(application=self.application).update(
            authentication_value={
                "type": "login",
                "login_value": ["OIDC", "LOCAL"],
                "default_value": "OIDC",
            }
        )

        with (
            patch("chat.serializers.chat_authentication.DatabaseModelManage.get_model", return_value=None),
            patch("chat.serializers.chat_authentication.get_key_pair_by_sql", return_value={"key": "rsa-key"}),
        ):
            access_token = ApplicationAccessToken.objects.get(application=self.application).access_token
            profile = ChatAuthProfileSerializer(data={"access_token": access_token}).profile()

        self.assertEqual(profile["default_value"], "OIDC")

    def test_auth_profile_exposes_configured_login_methods_without_local_fallback(self):
        ApplicationAccessToken.objects.filter(application=self.application).update(
            authentication_value={
                "type": "login",
                "login_value": ["OIDC"],
                "default_value": "OIDC",
            }
        )

        with (
            patch("chat.serializers.chat_authentication.DatabaseModelManage.get_model", return_value=None),
            patch("chat.serializers.chat_authentication.get_key_pair_by_sql", return_value={"key": "rsa-key"}),
        ):
            access_token = ApplicationAccessToken.objects.get(application=self.application).access_token
            profile = ChatAuthProfileSerializer(data={"access_token": access_token}).profile()

        self.assertEqual(profile["login_value"], ["LOCAL", "OIDC"])
        self.assertEqual(profile["configured_login_value"], ["OIDC"])


class ChatLogoutTest(SimpleTestCase):
    def test_https_logout_clears_cross_site_file_auth_cookie(self):
        request = APIRequestFactory().post(
            "/chat/api/v3/auth/logout?accessToken=access-token",
            HTTP_AUTHORIZATION="Bearer chat-token",
            HTTP_X_FORWARDED_PROTO="https",
        )
        force_authenticate(
            request,
            user=SimpleNamespace(
                id="chat-user-id",
                type="CHAT_USER",
                username="chat-user",
                email="chat-user@example.com",
                phone="",
                nick_name="Chat User",
            ),
        )

        with patch("chat.views.v3.chat.cache.delete"), patch("common.log.log.Log.save"):
            response = Logout.as_view()(request)

        cookie = response.cookies[FILE_AUTH_COOKIE]
        self.assertEqual(cookie["max-age"], 0)
        self.assertTrue(cookie["secure"])
        self.assertEqual(cookie["samesite"], "None")


def _chat_principal(**kwargs):
    return SimpleNamespace(
        id="chat-user-id",
        type="CHAT_USER",
        username="chat-user",
        profile=SimpleNamespace(),
        kwargs={"source": "LOCAL", **kwargs},
    )


class ChatFileAuthCookieTest(SimpleTestCase):
    def test_anonymous_auth_uses_same_cookie_path_as_logout(self):
        request = APIRequestFactory().post(
            "/chat/api/v3/auth/anonymous", {"access_token": "access-token"}, format="json"
        )

        with patch("chat.views.v3.chat.AnonymousAuthenticationSerializer") as serializer:
            serializer.return_value.auth.return_value = "anonymous-token"
            response = AnonymousAuthentication.as_view()(request)

        cookie = response.cookies[FILE_AUTH_COOKIE]
        self.assertEqual(cookie.value, "anonymous-token")
        self.assertEqual(cookie["path"], get_chat_user_cookie_path("access-token"))
        self.assertEqual(cookie["path"], "/chat/access-token")
        self.assertTrue(cookie["httponly"])

    def test_cookie_path_follows_configured_chat_path(self):
        with patch("common.auth.file_auth_cookie.CONFIG.get_chat_path", return_value="/custom-chat/"):
            self.assertEqual(get_chat_user_cookie_path("access-token"), "/custom-chat/access-token")
            self.assertEqual(get_chat_user_cookie_path(None), "/custom-chat/portal")

    def _get_profile(self, principal):
        request = APIRequestFactory().get(
            "/chat/api/v3/chat_user/profile",
            HTTP_AUTHORIZATION="Bearer chat-token",
            HTTP_X_FORWARDED_PROTO="https",
        )
        force_authenticate(request, user=principal)
        with patch("chat.views.v3.chat.ChatUserProfileSerializer") as serializer:
            serializer.return_value.profile.return_value = {"id": "chat-user-id"}
            return ChatUserProfileView.as_view()(request)

    def test_profile_reissues_cookie_for_application_scope(self):
        with patch("chat.views.v3.chat.ApplicationAccessToken.objects.filter") as filter_access_token:
            filter_access_token.return_value.values_list.return_value.first.return_value = "access-token"
            response = self._get_profile(_chat_principal(application_id="application-id"))

        filter_access_token.assert_called_once_with(application_id="application-id")
        cookie = response.cookies[FILE_AUTH_COOKIE]
        self.assertEqual(cookie.value, "chat-token")
        self.assertEqual(cookie["path"], "/chat/access-token")
        self.assertTrue(cookie["httponly"])
        self.assertTrue(cookie["secure"])
        self.assertEqual(cookie["samesite"], "None")
        self.assertEqual(cookie["max-age"], 7 * 24 * 3600)

    def test_profile_reissues_cookie_for_portal_scope(self):
        with patch("chat.views.v3.chat.ApplicationAccessToken.objects.filter") as filter_access_token:
            response = self._get_profile(_chat_principal())

        filter_access_token.assert_not_called()
        self.assertEqual(response.cookies[FILE_AUTH_COOKIE]["path"], "/chat/portal")

    def test_profile_skips_cookie_when_application_has_no_access_token(self):
        with patch("chat.views.v3.chat.ApplicationAccessToken.objects.filter") as filter_access_token:
            filter_access_token.return_value.values_list.return_value.first.return_value = None
            response = self._get_profile(_chat_principal(application_id="application-id"))

        self.assertNotIn(FILE_AUTH_COOKIE, response.cookies)
