from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from common.auth.constants.permission_constants import PermissionConstants
from common.auth.handle.impl.user_token import get_auth
from common.auth.struct.auth import Auth, Principal
from common.constants.authentication_type import UserType
from common.database_model_manage.database_model_manage import DatabaseModelManage
from folders.serializers.folder import FolderSerializer, get_folder_type
from maxkb.const import CONFIG
from users.models import User


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}})
class FolderWritePermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create(username="folder-owner", role="USER")
        cls.member = User.objects.create(username="folder-member", role="USER")
        cls.folders = {}
        for source in ("APPLICATION", "KNOWLEDGE", "TOOL"):
            model = get_folder_type(source)
            model.objects.get_or_create(id="default", defaults={"name": "root"})
            folder = FolderSerializer.Create(
                data={"workspace_id": "default", "source": source, "user_id": cls.owner.id}
            ).insert({"name": "original", "desc": "private"})
            cls.folders[source] = model.objects.get(pk=folder["id"])

    def setUp(self):
        # Use the community role and permission mapping even in an integrated deployment.
        self.enterContext(patch.dict(DatabaseModelManage.model_dict, {"workspace_user_role_mapping": None}))
        self.client = APIClient()

    def authenticate(self, user, auth=None):
        self.client.force_authenticate(
            user=Principal(user.id, UserType.SYSTEM_USER, user), token=auth or get_auth(user)
        )

    def url(self, source):
        return f"{CONFIG.get_admin_path()}/api/workspace/default/{source}/folder/{self.folders[source].pk}"

    def assert_response(self, response, code):
        self.assertEqual(response.status_code, code)
        self.assertEqual(response.json()["code"], code)

    def test_membership_alone_does_not_allow_renaming_or_deleting_an_empty_folder(self):
        self.authenticate(self.member)
        for source, folder in self.folders.items():
            url = self.url(source)
            with self.subTest(source=source, method="PUT"):
                self.assert_response(self.client.put(url, {"name": "changed", "desc": "changed"}, format="json"), 403)
                folder.refresh_from_db()
                self.assertEqual((folder.name, folder.desc), ("original", "private"))
            with self.subTest(source=source, method="DELETE"):
                self.assert_response(self.client.delete(url), 403)
                self.assertTrue(get_folder_type(source).objects.filter(pk=folder.pk).exists())

    def test_folder_grants_are_specific_to_the_target_and_operation(self):
        folder = self.folders["APPLICATION"]
        url = self.url("APPLICATION")
        target_key = f"APPLICATION:w:default:r:{folder.pk}"
        edit = PermissionConstants.APPLICATION_FOLDER_EDIT.value.bit()
        delete = PermissionConstants.APPLICATION_FOLDER_DELETE.value.bit()
        auth = Auth(
            roles={"USER:w:default"},
            permissions={
                "APPLICATION:w:default": edit | delete,
                "APPLICATION:w:default:r:other": edit | delete,
                f"APPLICATION:w:other:r:{folder.pk}": edit | delete,
                target_key: PermissionConstants.APPLICATION_FOLDER_READ.value.bit(),
            },
        )
        self.authenticate(self.member, auth)
        self.assert_response(self.client.put(url, {"name": "changed"}, format="json"), 403)
        self.assert_response(self.client.delete(url), 403)
        auth.permissions[target_key] = edit
        self.assert_response(self.client.put(url, {"name": "changed"}, format="json"), 200)
        self.assert_response(self.client.delete(url), 403)
        auth.permissions[target_key] = delete
        self.assert_response(self.client.put(url, {"name": "changed again"}, format="json"), 403)
        self.assert_response(self.client.delete(url), 200)

    def test_custom_workspace_manager_is_limited_to_granted_operations(self):
        auth = Auth(
            roles={"EXTENDS_WORKSPACE_MANAGE:w:default"},
            permissions={
                "APPLICATION_WORKSPACE_MANAGE:w:default": PermissionConstants.APPLICATION_FOLDER_EDIT.value.bit()
            },
        )
        self.authenticate(self.member, auth)
        url = self.url("APPLICATION")
        self.assert_response(self.client.put(url, {"name": "updated"}, format="json"), 200)
        self.assert_response(self.client.delete(url), 403)

    def assert_can_edit_and_delete(self):
        for source, folder in self.folders.items():
            with self.subTest(source=source):
                url = self.url(source)
                self.assert_response(self.client.put(url, {"name": "updated", "desc": "new"}, format="json"), 200)
                folder.refresh_from_db()
                self.assertEqual((folder.name, folder.desc), ("updated", "new"))
                self.assert_response(self.client.delete(url), 200)
                self.assertFalse(get_folder_type(source).objects.filter(pk=folder.pk).exists())

    def test_creator_can_manage_own_folders(self):
        self.authenticate(self.owner)
        self.assert_can_edit_and_delete()

    def test_workspace_manager_can_manage_other_users_folders(self):
        self.authenticate(User.objects.create(username="folder-admin", role="ADMIN"))
        self.assert_can_edit_and_delete()
