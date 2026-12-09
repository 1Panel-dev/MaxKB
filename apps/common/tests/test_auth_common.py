from types import SimpleNamespace
from unittest.mock import patch

from django.core import signing
from django.test import SimpleTestCase

from common.auth.common import ChatToken, SystemToken, parse_token
from common.auth.handle.impl import chat_user_token, user_token
from common.auth.handle.impl.chat_user_token import ChatUserToken
from common.auth.handle.impl.user_token import UserToken
from common.auth.struct.auth import Auth
from common.constants.authentication_type import AuthenticationType


class TokenSourceTests(SimpleTestCase):
    def test_token_source_survives_encoding_and_parsing(self):
        with patch("common.auth.common.get_key", return_value="test-signing-key"):
            system_details = signing.loads(
                SystemToken("system-user", AuthenticationType.SYSTEM_USER, source="OIDC").to_token(),
                key="test-signing-key",
            )
            system_token = parse_token(
                SystemToken("system-user", AuthenticationType.SYSTEM_USER, source="OIDC").to_token()
            )
            chat_details = signing.loads(
                ChatToken("chat-user", AuthenticationType.CHAT_USER, "LOCAL", source="OIDC").to_token(),
                key="test-signing-key",
            )
            chat_token = parse_token(
                ChatToken("chat-user", AuthenticationType.CHAT_USER, "LOCAL", source="OIDC").to_token()
            )

        self.assertEqual(system_details["source"], "OIDC")
        self.assertEqual(system_token.source, "OIDC")
        self.assertEqual(chat_details["source"], "OIDC")
        self.assertEqual(chat_token.source, "OIDC")


class TokenHandlerSourceTests(SimpleTestCase):
    def test_system_token_handler_exposes_login_source(self):
        user = SimpleNamespace(id="system-user", is_active=True, password="password-hash", source="LOCAL")

        def token_details():
            return {
                "id": "system-user",
                "type": AuthenticationType.SYSTEM_USER.value,
                "source": "OIDC",
            }

        with (
            patch.object(user_token, "cache") as token_cache,
            patch.object(user_token, "QuerySet") as query_set,
            patch.object(user_token, "get_auth", return_value=Auth(set(), {})),
            patch.object(user_token.CONFIG, "get_session_timeout", return_value=3600),
        ):
            token_cache.get.return_value = SimpleNamespace(password="password-hash")
            query_set.return_value.get.return_value = user
            principal, _ = UserToken().handle(None, "token", token_details)

        self.assertEqual(principal.kwargs["source"], "OIDC")

    def test_chat_token_handler_exposes_login_source(self):
        user = SimpleNamespace(id="chat-user", source="LOCAL", is_active=True, password="password-hash")

        def token_details():
            return {
                "id": "chat-user",
                "type": AuthenticationType.CHAT_USER.value,
                "login_type": "LOCAL",
                "source": "OIDC",
            }

        with (
            patch.object(chat_user_token, "cache") as session_cache,
            patch.object(chat_user_token, "QuerySet") as query_set,
            patch.object(chat_user_token, "get_auth", return_value=Auth(set(), {})),
        ):
            session_cache.get.return_value = SimpleNamespace(password="password-hash")
            query_set.return_value.filter.return_value.first.return_value = user
            principal, _ = ChatUserToken().handle(None, "token", token_details)

        self.assertEqual(principal.kwargs["source"], "OIDC")
