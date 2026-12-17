from types import SimpleNamespace
from unittest.mock import patch

import uuid_utils.compat as uuid
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from common.auth.file_auth_cookie import FILE_AUTH_COOKIE
from common.auth.struct.auth import Auth
from maxkb.const import CONFIG
from users.models import User
from users.serializers.user import UserProfileSerializer
from users.views.user import UserProfileView


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "user-profile-tests",
        }
    }
)
class UserProfilePasswordCacheTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.user = User(
            id=uuid.uuid4(),
            username="profile-user",
            nick_name="Profile User",
            email="profile@example.com",
            password="hash-v1",
            role="USER",
            source="LOCAL",
            language="en-US",
        )
        self.auth = Auth(roles=set(), permissions={})

    def _profile(self, source=None):
        with (
            patch("users.serializers.user.DatabaseModelManage.get_model", return_value=None),
            patch("users.serializers.user.get_workspace_list_by_user", return_value=[]),
        ):
            return UserProfileSerializer().profile(self.user, self.auth, source=source)

    def test_profile_caches_default_password_check_for_same_hash(self):
        with patch("users.serializers.user.password_verify", return_value=True) as verify_password:
            first = self._profile()
            second = self._profile()

        self.assertTrue(first["is_edit_password"])
        self.assertTrue(second["is_edit_password"])
        verify_password.assert_called_once()

    def test_profile_rechecks_when_password_hash_changes(self):
        with patch("users.serializers.user.password_verify", side_effect=[True, False]) as verify_password:
            first = self._profile()
            self.user.password = "hash-v2"
            second = self._profile()

        self.assertTrue(first["is_edit_password"])
        self.assertFalse(second["is_edit_password"])
        self.assertEqual(verify_password.call_count, 2)

    def test_profile_uses_login_source_for_password_visibility(self):
        profile = self._profile(source="OIDC")

        self.assertEqual(profile["source"], "OIDC")
        self.assertFalse(profile["is_edit_password"])

    def test_profile_does_not_mask_third_party_source_with_local_login(self):
        self.user.source = "lark"

        profile = self._profile(source="LOCAL")

        self.assertEqual(profile["source"], "lark")
        self.assertFalse(profile["is_edit_password"])


class UserProfileFileAuthCookieTests(SimpleTestCase):
    def test_profile_reissues_admin_file_auth_cookie(self):
        request = APIRequestFactory().get("/admin/api/user/profile", HTTP_AUTHORIZATION="Bearer admin-token")
        force_authenticate(request, user=SimpleNamespace(profile=SimpleNamespace(), kwargs={"source": "LOCAL"}))

        with patch("users.views.user.UserProfileSerializer") as serializer:
            serializer.return_value.profile.return_value = {"id": "user-id"}
            response = UserProfileView.as_view()(request)

        cookie = response.cookies[FILE_AUTH_COOKIE]
        self.assertEqual(cookie.value, "admin-token")
        self.assertEqual(cookie["path"], CONFIG.get_admin_path())
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(cookie["max-age"], 7 * 24 * 3600)
