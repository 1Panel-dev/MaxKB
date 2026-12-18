from unittest.mock import call, patch

from django.test import TestCase
from langchain_core.messages import AIMessageChunk
from rest_framework.test import APIClient

from common.auth.constants.permission_constants import PermissionConstants
from common.auth.struct.auth import Auth, Principal
from common.constants.authentication_type import UserType
from common.database_model_manage.database_model_manage import DatabaseModelManage
from maxkb.const import CONFIG
from models_provider.models import Model
from models_provider.serializers.chat_completion_serializers import ChatCompletionSerializers
from models_provider.serializers.prompt_generate_serializers import PromptGenerateSerializers
from models_provider.tools import get_model_by_id
from users.models import User


class WorkspaceGenerationPermissionTests(TestCase):
    endpoints = ("prompt_generate", "chat_completion")
    workspace = "generation-a"

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create(username="model-reader")
        cls.local = Model.objects.create(name="Local", workspace_id=cls.workspace, model_type="LLM")
        cls.foreign = Model.objects.create(name="Foreign", workspace_id="generation-b", model_type="LLM")
        cls.shared = Model.objects.create(name="Shared", workspace_id="None", model_type="LLM")

    def setUp(self):
        self.client = APIClient()
        self.cache = self.enterContext(patch("models_provider.tools.ModelManage.get_model"))
        self.cache.return_value.stream.return_value = [AIMessageChunk(content="generated")]
        self.grants = set()

        def authorized(queryset, workspace_id):
            self.assertEqual(workspace_id, self.workspace)
            return queryset.filter(pk__in=self.grants)

        self.enterContext(patch.dict(DatabaseModelManage.model_dict, {"get_authorized_model": authorized}))
        self.authenticate()

    def authenticate(self, role="USER", permissions=None):
        self.client.force_authenticate(
            Principal(self.user.pk, UserType.SYSTEM_USER, self.user),
            Auth({f"{role}:w:{self.workspace}"}, permissions or {}),
        )

    def post(self, endpoint, model, **extra):
        prefix = f"{CONFIG.get_admin_path()}/api/workspace/{self.workspace}"
        path = f"/model/{model.id}/{endpoint}"
        payload = {
            "model_id": str(model.id),
            "messages": [{"role": "user", "content": "Hello"}],
            "prompt": "{userInput}",
            **extra,
        }
        return self.client.post(prefix + path, payload, format="json")

    def assert_denied(self, model, **extra):
        self.cache.reset_mock()
        for endpoint in self.endpoints:
            with self.subTest(endpoint=endpoint, model=model.name):
                response = self.post(endpoint, model, **extra)
                self.assertEqual(response.status_code, 403)
                self.assertFalse(response.streaming)
        self.cache.assert_not_called()

    def assert_allowed(self, model, **extra):
        for endpoint in self.endpoints:
            with self.subTest(endpoint=endpoint, model=model.name):
                response = self.post(endpoint, model, **extra)
                self.assertEqual(response.status_code, 200)
                self.assertIn(b"generated", b"".join(response.streaming_content))

    def test_private_model_requires_read_access_to_that_model(self):
        self.assert_denied(self.local)
        permission = PermissionConstants.MODEL_READ.get_workspace_model_permission()(
            None, {"workspace_id": self.workspace, "model_id": str(self.local.pk)}
        )
        self.authenticate(permissions={permission.get_resource_permission_key(self.local.pk): permission.bit()})
        self.assert_allowed(self.local, workspace_id=self.foreign.workspace_id)
        other = Model.objects.create(name="Other", workspace_id=self.workspace, model_type="LLM")
        self.assert_denied(other)

    def test_workspace_manager_cannot_change_workspace_or_system_scope_in_body(self):
        self.authenticate(role="WORKSPACE_MANAGE")
        self.assert_allowed(self.local)
        self.assert_denied(self.foreign, workspace_id=self.foreign.workspace_id, system_scope="resource")
        self.assert_denied(self.shared, workspace_id="None", system_scope="shared")

    def test_custom_role_can_use_granted_shared_models_without_private_access(self):
        permission = PermissionConstants.MODEL_READ.get_workspace_permission()(None, {"workspace_id": self.workspace})
        self.grants.add(self.shared.pk)
        self.authenticate(role="EXTENDS_USER")
        self.assert_denied(self.shared)
        self.authenticate(
            role="EXTENDS_USER", permissions={permission.get_resource_permission_key(None): permission.bit()}
        )
        self.assert_allowed(self.shared)
        self.assert_denied(self.local)
        self.assert_denied(self.foreign)
        self.grants.clear()
        self.assert_denied(self.shared)

    def test_shared_models_require_a_current_workspace_grant(self):
        self.grants.update([self.foreign.pk, self.shared.pk])
        self.assert_denied(self.foreign)
        with (
            patch("models_provider.views.model.PromptGenerateSerializers", wraps=PromptGenerateSerializers) as prompt,
            patch("models_provider.views.model.ChatCompletionSerializers", wraps=ChatCompletionSerializers) as chat,
            patch("models_provider.tools.get_model_by_id", wraps=get_model_by_id) as lookup,
        ):
            self.assert_allowed(self.shared, workspace_id=self.foreign.workspace_id)
        for serializer in (prompt, chat):
            self.assertEqual(serializer.call_args.kwargs["data"]["workspace_id"], self.workspace)
            self.assertNotIn("workspace_id", serializer.call_args.kwargs["context"])
        self.assertEqual(lookup.call_args_list, [call(str(self.shared.pk), self.workspace)] * len(self.endpoints))
        self.grants.clear()
        self.assert_denied(self.shared)
        with patch.dict(DatabaseModelManage.model_dict, {"get_authorized_model": None}):
            self.assert_denied(self.shared)
