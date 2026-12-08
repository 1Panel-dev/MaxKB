from django.test import TestCase

from application.models import Application, ApplicationAccessToken, ApplicationFolder
from chat.serializers.portal import PortalApplicationAuthMixin
from common.auth.constants.group_constants import Group
from common.auth.handle.impl.chat_user_token import get_auth
from system_manage.models import ChatUser, ResourceChatUserAuthorize, ResourceType, UserGroup


class PortalLoginTypeFilterTests(TestCase):
    def setUp(self):
        folder, _ = ApplicationFolder.objects.get_or_create(id="default", defaults={"name": "默认分组"})
        self.public_application = Application.objects.create(
            name="公开应用", folder=folder, is_publish=True, is_portal=True
        )
        ApplicationAccessToken.objects.create(
            application=self.public_application, access_token="portal-public-token", authentication=False
        )
        self.local_application = Application.objects.create(
            name="账号登录应用", folder=folder, is_publish=True, is_portal=True
        )
        self.local_access_token = ApplicationAccessToken.objects.create(
            application=self.local_application,
            access_token="portal-local-token",
            authentication=True,
            authentication_value={"type": "login", "login_value": ["LOCAL"]},
        )
        self.user = ChatUser.objects.create(
            username="portal-user", nick_name="Portal User", password="encrypted-password", source="LOCAL"
        )
        group = UserGroup.objects.create(name="portal users")
        ResourceChatUserAuthorize.objects.create(
            user_group=group,
            user=self.user,
            resource_id=self.local_application.id,
            resource_type=ResourceType.APPLICATION.value,
            is_auth=True,
        )

    def authorized_ids(self, login_type, check_login_type=True):
        return {
            str(item)
            for item in PortalApplicationAuthMixin.get_authorized_application_ids(
                str(self.user.id), login_type, check_login_type
            )
        }

    def test_matching_login_type_returns_login_application(self):
        self.assertEqual(
            self.authorized_ids("LOCAL"), {str(self.public_application.id), str(self.local_application.id)}
        )

    def test_unmatched_login_type_hides_login_application(self):
        self.assertEqual(self.authorized_ids("OIDC"), {str(self.public_application.id)})

    def test_missing_login_type_returns_only_public_applications(self):
        self.assertEqual(self.authorized_ids(None), {str(self.public_application.id)})

    def test_scan_login_type_matches_database_value(self):
        for login_type in ("dingtalk", "wecom", "lark", "OAuth2"):
            with self.subTest(login_type=login_type):
                self.local_access_token.authentication_value = {
                    "type": "login",
                    "login_value": [login_type],
                }
                self.local_access_token.save(update_fields=["authentication_value"])
                self.assertIn(str(self.local_application.id), self.authorized_ids(login_type))

    def test_login_type_match_uses_exact_database_value(self):
        self.local_access_token.authentication_value = {"type": "login", "login_value": ["dingtalk"]}
        self.local_access_token.save(update_fields=["authentication_value"])
        self.assertNotIn(str(self.local_application.id), self.authorized_ids("DINGTALK"))

    def test_api_key_returns_all_authorized_applications_regardless_of_login_type(self):
        self.assertEqual(
            self.authorized_ids("OIDC", check_login_type=False),
            {str(self.public_application.id), str(self.local_application.id)},
        )

    def test_api_key_auth_grants_authorized_application_regardless_of_login_type(self):
        permission_key = f"{Group.CHAT_USER}:r:{self.local_application.id}"
        self.assertFalse(get_auth("OIDC", str(self.user.id), None).permissions.get(permission_key))
        self.assertTrue(
            get_auth("OIDC", str(self.user.id), None, check_login_type=False).permissions.get(permission_key)
        )

    def test_application_api_key_is_treated_as_anonymous(self):
        # ApplicationKey 的 Principal id 是应用 API Key 的 id，不带 login_type，只能看到公开应用
        application_api_key_id = "01a1f6cf-9369-77d2-abf6-70f9db09c495"
        for check_login_type in (True, False):
            ids = {
                str(item)
                for item in PortalApplicationAuthMixin.get_authorized_application_ids(
                    application_api_key_id, None, check_login_type
                )
            }
            self.assertEqual(ids, {str(self.public_application.id)})
