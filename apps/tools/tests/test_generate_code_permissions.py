from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from common.auth.constants.permission_constants import PermissionConstants
from common.auth.struct.auth import Auth
from common.database_model_manage.database_model_manage import DatabaseModelManage
from maxkb.const import CONFIG
from models_provider.models import Model
from models_provider.tools import get_model_by_id
from tools.serializers.tool import ToolSerializer


class ToolGenerateCodePermissionTests(TestCase):
    workspace = "tools-a"

    @classmethod
    def setUpTestData(cls):
        cls.local = Model.objects.create(name="Local", workspace_id=cls.workspace, model_type="LLM")
        cls.foreign = Model.objects.create(name="Foreign", workspace_id="tools-b", model_type="LLM")
        cls.shared = Model.objects.create(name="Shared", workspace_id="None", model_type="LLM")

    def setUp(self):
        self.cache = self.enterContext(patch("models_provider.tools.ModelManage.get_model"))
        self.cache.return_value.stream.return_value = [SimpleNamespace(content="generated")]
        self.client = APIClient()

    def post(self, model, *, role="USER", permissions=None, **extra):
        auth = Auth({f"{role}:w:{self.workspace}"}, permissions or {})
        self.client.force_authenticate(user=SimpleNamespace(id="user"), token=auth)
        return self.client.post(
            f"{CONFIG.get_admin_path()}/api/workspace/{self.workspace}/tool/generate_code",
            {
                "model_id": str(model.pk),
                "messages": [{"role": "user", "content": "Hello"}],
                "prompt": "{userInput}",
                **extra,
            },
            format="json",
        )

    def test_code_generation_requires_model_read_permission(self):
        denied = self.post(self.local)
        self.assertEqual(denied.status_code, 403)
        self.assertFalse(denied.streaming)
        self.cache.assert_not_called()
        permission = PermissionConstants.MODEL_READ.get_workspace_model_permission()(
            None, {"workspace_id": self.workspace, "model_id": str(self.local.id)}
        )
        response = self.post(
            self.local,
            permissions={permission.get_resource_permission_key(self.local.id): permission.bit()},
            workspace_id=self.foreign.workspace_id,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"generated", b"".join(response.streaming_content))

    def test_only_llms_in_the_route_workspace_are_available_to_managers(self):
        speech = Model.objects.create(name="Speech", workspace_id=self.workspace, model_type="TTS")
        for model in (speech, self.foreign):
            with self.subTest(model=model.name):
                response = self.post(model, role="WORKSPACE_MANAGE", workspace_id=model.workspace_id)
                self.assertEqual(response.status_code, 403)
        self.cache.assert_not_called()

    def test_custom_tool_editor_cannot_use_workspace_read_in_place_of_a_private_model_grant(self):
        permissions = {}
        for constant in (PermissionConstants.TOOL_EDIT, PermissionConstants.MODEL_READ):
            permission = constant.get_workspace_permission()(None, {"workspace_id": self.workspace})
            permissions[permission.get_resource_permission_key(None)] = permission.bit()
        editor = {"role": "EXTENDS_USER", "permissions": permissions}
        self.assertEqual(self.post(self.local, **editor).status_code, 403)
        self.cache.assert_not_called()
        permission = PermissionConstants.MODEL_READ.get_workspace_model_permission()(
            None, {"workspace_id": self.workspace, "model_id": str(self.local.id)}
        )
        permissions[permission.get_resource_permission_key(self.local.id)] = permission.bit()
        response = self.post(self.local, **editor)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"generated", b"".join(response.streaming_content))

    def test_shared_model_requires_workspace_grant(self):
        with patch.dict(DatabaseModelManage.model_dict, {"get_authorized_model": None}):
            self.assertEqual(self.post(self.shared, workspace_id="None").status_code, 403)
            self.cache.assert_not_called()

        def authorized(queryset, workspace_id):
            self.assertEqual(workspace_id, self.workspace)
            return queryset.filter(pk=self.shared.pk)

        with (
            patch.dict(DatabaseModelManage.model_dict, {"get_authorized_model": authorized}),
            patch.object(ToolSerializer, "GenerateCodeSerializer", wraps=ToolSerializer.GenerateCodeSerializer) as code,
            patch("models_provider.tools.get_model_by_id", wraps=get_model_by_id) as lookup,
        ):
            response = self.post(self.shared, workspace_id=self.foreign.workspace_id)
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"generated", b"".join(response.streaming_content))
        self.assertEqual(code.call_args.kwargs["data"]["workspace_id"], self.workspace)
        self.assertNotIn("workspace_id", code.call_args.kwargs["context"])
        lookup.assert_called_once_with(str(self.shared.pk), self.workspace)
