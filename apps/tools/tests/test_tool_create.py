import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.utils.translation import override
from rest_framework.test import APIRequestFactory, force_authenticate

from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from knowledge.models import File, FileSourceType
from system_manage.models.log_management import Log
from tools.models import Tool, ToolFolder, ToolScope, ToolType
from tools.views.tool import ToolView
from users.models import User


class WorkspaceToolCreateTests(TestCase):
    workspace_id = "tool-create-test"

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="tool-creator")
        ToolFolder.objects.create(id=cls.workspace_id, workspace_id=cls.workspace_id, name="Tools")

    def submit(self, payload, *, role=RoleConstants.USER, permissions=None):
        request = APIRequestFactory().post(f"/workspace/{self.workspace_id}/tool", payload, format="json")
        workspace_role = role.get_workspace_role()(None, {"workspace_id": self.workspace_id})
        force_authenticate(
            request,
            user=SimpleNamespace(id=self.user.id, type="test"),
            token=SimpleNamespace(roles=[str(workspace_role)], permissions=permissions or {}),
        )
        with override("en"):
            response = ToolView.as_view()(request, workspace_id=self.workspace_id)
        return response.status_code, json.loads(response.content)

    def assert_name_error(self, payload, message, expected_object):
        status, body = self.submit(payload)
        self.assertEqual((status, body["code"]), (400, 400))
        self.assertIn("tool name", body["message"].lower())
        self.assertIn(message, body["message"].lower())
        self.assertFalse(Tool.objects.filter(workspace_id=self.workspace_id).exists())
        audit = Log.objects.get(workspace_id=self.workspace_id, operate="Create tool")
        self.assertEqual(audit.operation_object, expected_object)

    def test_missing_name(self):
        self.assert_name_error({"code": "pass", "desc": "Example"}, "required", {})

    def test_null_name(self):
        self.assert_name_error({"name": None, "code": "pass", "desc": "Example"}, "null", {})

    def test_empty_payload(self):
        self.assert_name_error({}, "required", {})

    def test_blank_name(self):
        self.assert_name_error({"name": "", "code": "pass", "desc": "Example"}, "blank", "")

    @patch("tools.serializers.tool.UserResourcePermissionSerializer.auth_resource")
    def test_valid_name_is_saved_and_audited(self, grant):
        status, body = self.submit({"name": "Example", "code": "pass", "desc": "Example"})
        self.assertEqual((status, body["code"]), (200, 200))
        tool = Tool.objects.get(id=body["data"]["id"], workspace_id=self.workspace_id)
        self.assertEqual(tool.name, "Example")
        grant.assert_called_once_with(str(tool.id))
        audit = Log.objects.get(workspace_id=self.workspace_id, operate="Create tool")
        self.assertEqual(audit.operation_object, tool.name)

    def create_skill(self):
        self.enterContext(patch("system_manage.serializers.user_resource_permission.clear_user_permission_cache"))
        self.enterContext(patch("knowledge.models.knowledge.is_seaweedfs_enabled", return_value=True))
        self.storage = self.enterContext(patch("knowledge.models.knowledge.get_s3_client")).return_value
        self.storage.get_object.side_effect = lambda **kwargs: {"Body": BytesIO(b"skill package")}
        upload = File(file_name="example.zip", meta={"user_id": str(self.user.pk), "skill_file": True})
        upload.save(b"skill package")
        status, body = self.submit({"name": "Skill", "desc": "", "tool_type": ToolType.SKILL, "code": str(upload.pk)})
        self.assertEqual((status, body["code"]), (200, 200))
        self.storage.get_object.reset_mock()
        return Tool.objects.get(pk=body["data"]["id"])

    def copy_skill(self, source, *, role=RoleConstants.USER, edit=True):
        permission = PermissionConstants.TOOL_EDIT.get_workspace_tool_permission()(
            None, {"workspace_id": self.workspace_id, "tool_id": str(source.pk)}
        )
        return self.submit(
            {"name": "Skill copy", "desc": "", "tool_type": ToolType.SKILL, "code": source.code},
            role=role,
            permissions={permission.get_resource_permission_key(source.pk): permission.bit()} if edit else {},
        )

    def test_workspace_creator_can_copy_own_skill_without_reuploading(self):
        source = self.create_skill()
        status, body = self.copy_skill(source)

        self.assertEqual((status, body["code"]), (200, 200), body["message"])
        copy = Tool.objects.get(pk=body["data"]["id"], workspace_id=self.workspace_id, scope=ToolScope.WORKSPACE)
        self.assertNotEqual(source.pk, copy.pk)
        self.assertNotEqual(source.code, copy.code)
        for tool in (source, copy):
            file = File.objects.get(pk=tool.code, source_id=str(tool.pk), source_type=FileSourceType.TOOL)
            self.assertEqual(file.file_name, "example.zip")
            self.assertTrue(file.meta["skill_file"])

    def test_workspace_manager_can_copy_own_skill_without_a_separate_resource_grant(self):
        source = self.create_skill()
        status, body = self.copy_skill(source, role=RoleConstants.WORKSPACE_MANAGE, edit=False)
        self.assertEqual((status, body["code"]), (200, 200), body["message"])
        self.assertNotEqual(source.code, body["data"]["code"])

    def test_workspace_creator_needs_edit_access_to_the_source_skill(self):
        source = self.create_skill()
        status, body = self.copy_skill(source, edit=False)
        self.assertEqual((status, body["code"]), (403, 403))
        self.storage.get_object.assert_not_called()

    def test_workspace_copy_checks_owner_workspace_and_scope_even_with_edit_access(self):
        source = self.create_skill()
        original = {"user_id": self.user.pk, "workspace_id": self.workspace_id, "scope": ToolScope.WORKSPACE}
        for changes in ({"user_id": uuid4()}, {"workspace_id": "elsewhere"}, {"scope": ToolScope.SHARED}):
            with self.subTest(changes=changes):
                Tool.objects.filter(pk=source.pk).update(**(original | changes))
                status, body = self.copy_skill(source)
                self.assertEqual((status, body["code"]), (403, 403))
        self.storage.get_object.assert_not_called()
        self.assertFalse(Tool.objects.filter(name="Skill copy").exists())
