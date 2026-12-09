from types import SimpleNamespace
from unittest.mock import patch

from django.core import signing
from django.test import SimpleTestCase

from common.auth.common import ChatToken
from common.auth.handle.impl import chat_user_token
from common.auth.handle.impl.chat_user_token import ChatUserToken
from common.auth.struct.auth import Auth
from common.constants.authentication_type import AuthenticationType
from common.exception.app_exception import AppAuthenticationFailed, AppUnauthorizedFailed
from oss.serializers import file as file_serializer


class ChatUserSessionTests(SimpleTestCase):
    def setUp(self):
        self.user = SimpleNamespace(id="chat-user", is_active=True, password="hash-v1")
        self.cache = self.enterContext(patch.object(chat_user_token, "cache"))
        self.query_set = self.enterContext(patch.object(chat_user_token, "QuerySet"))
        self.query_set.return_value.filter.return_value.first.return_value = self.user
        self.enterContext(patch.object(chat_user_token, "get_auth", return_value=Auth(set(), {})))
        self.enterContext(patch.object(chat_user_token.CONFIG, "get_session_timeout", return_value=3600))

    @staticmethod
    def details(login_type):
        return lambda: {"id": "chat-user", "type": AuthenticationType.CHAT_USER.value, "login_type": login_type}

    def test_login_token_without_session_is_rejected(self):
        # 退出登录、会话过期或升级前签发的永久令牌：缓存中没有会话
        self.cache.get.return_value = None
        with self.assertRaises(AppAuthenticationFailed):
            ChatUserToken().handle(None, "token", self.details("LOCAL"))

    def test_login_token_with_session_is_accepted_and_renewed(self):
        self.cache.get.return_value = SimpleNamespace(password="hash-v1")
        principal, _ = ChatUserToken().handle(None, "token", self.details("LDAP"))
        self.assertEqual(principal.id, "chat-user")
        self.cache.get.assert_called_once_with("token", version="CHAT_USER_TOKEN")
        self.cache.touch.assert_called_once_with("token", timeout=3600, version="CHAT_USER_TOKEN")

    def test_password_change_or_disabled_user_revokes_existing_session(self):
        self.cache.get.return_value = SimpleNamespace(password="hash-v1")
        for user in (
            SimpleNamespace(id="chat-user", is_active=True, password="hash-v2"),
            SimpleNamespace(id="chat-user", is_active=False, password="hash-v1"),
        ):
            self.query_set.return_value.filter.return_value.first.return_value = user
            with self.subTest(user=user), self.assertRaises(AppAuthenticationFailed):
                ChatUserToken().handle(None, "token", self.details("LOCAL"))
        self.cache.touch.assert_not_called()

    def test_anonymous_token_does_not_require_session(self):
        principal, _ = ChatUserToken().handle(None, "token", self.details("ANNOTATION"))
        self.assertEqual(principal.id, "chat-user")
        self.cache.get.assert_not_called()


class ChatUserFileCookieSessionTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(patch("common.auth.common.get_key", return_value="test-signing-key"))
        self.cache = self.enterContext(patch.object(chat_user_token, "cache"))
        self.enterContext(patch.object(chat_user_token.CONFIG, "get_session_timeout", return_value=3600))
        chat_users = self.enterContext(patch.object(file_serializer.ChatUser, "objects"))
        chat_users.filter.return_value.first.return_value = SimpleNamespace(is_active=True, password="hash-v1")
        self.token = ChatToken("chat-user", AuthenticationType.CHAT_USER, "LOCAL").to_token()

    def test_file_cookie_follows_login_session(self):
        self.cache.get.return_value = None
        with self.assertRaises(AppUnauthorizedFailed):
            file_serializer.parse_file_token(self.token)

        self.cache.get.return_value = SimpleNamespace(password="hash-v1")
        token = file_serializer.parse_file_token(self.token)
        self.assertEqual(token.id, "chat-user")

    def test_anonymous_file_cookie_is_not_session_bound(self):
        anonymous = signing.dumps(
            {"id": "guest", "type": AuthenticationType.CHAT_USER.value, "login_type": "ANNOTATION"},
            key="test-signing-key",
        )
        self.assertEqual(file_serializer.parse_file_token(anonymous).id, "guest")
        self.cache.get.assert_not_called()
