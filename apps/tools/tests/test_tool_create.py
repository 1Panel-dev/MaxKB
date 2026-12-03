import json
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from django.utils.translation import override
from rest_framework.test import APIRequestFactory, force_authenticate

from common.auth.constants.role_constants import RoleConstants
from system_manage.models.log_management import Log
from tools.models import Tool, ToolFolder
from tools.views.tool import ToolView
from users.models import User


class WorkspaceToolCreateTests(TestCase):
    workspace_id = "tool-create-test"

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="tool-creator")
        ToolFolder.objects.create(id=cls.workspace_id, workspace_id=cls.workspace_id, name="Tools")

    def submit(self, payload):
        request = APIRequestFactory().post(f"/workspace/{self.workspace_id}/tool", payload, format="json")
        role = RoleConstants.USER.get_workspace_role()(None, {"workspace_id": self.workspace_id})
        force_authenticate(
            request,
            user=SimpleNamespace(id=self.user.id, type="test"),
            token=SimpleNamespace(roles=[str(role)], permissions={}),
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
