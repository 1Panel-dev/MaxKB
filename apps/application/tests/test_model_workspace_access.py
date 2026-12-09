import pickle
from unittest.mock import Mock, patch
from uuid import uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from application.models import Application, ApplicationFolder, ApplicationVersion
from application.serializers.application import (
    ApplicationOperateSerializer,
    ApplicationSerializer,
    ApplicationSerializerModel,
    MKInstance,
)
from application.workflow.common import Node, WorkflowType
from application.workflow.nodes.ai_chat_node.ai_chat_node import AIChatNode
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.exception.app_exception import NotFound404
from models_provider.models import Model
from models_provider.tools import get_model_by_id, get_model_instance_by_model_workspace_id


class ApplicationModelWorkspaceTests(TestCase):
    workspace = "workspace-a"

    @classmethod
    def setUpTestData(cls):
        cls.folder = ApplicationFolder.objects.create(id="model-access", name="Apps", workspace_id=cls.workspace)
        cls.local = Model.objects.create(name="local", workspace_id=cls.workspace)
        cls.foreign = Model.objects.create(name="private", workspace_id="workspace-b")
        cls.shared = Model.objects.create(name="shared", workspace_id="None")
        cls.app = Application.objects.create(name="Agent", folder=cls.folder, workspace_id=cls.workspace)

    def setUp(self):
        actor = {"user_id": str(uuid4()), "workspace_id": self.workspace}
        self.create = ApplicationSerializer(data=actor)
        self.operate = ApplicationOperateSerializer(data={**actor, "application_id": str(self.app.id)})

    def test_simple_create_accepts_local_model_and_rejects_foreign_model(self):
        data = {
            "name": "Chat",
            "desc": "test",
            "prologue": "Hello",
            "type": "SIMPLE",
            "folder_id": self.folder.pk,
            "dialogue_number": 0,
            "knowledge_id_list": [],
            "knowledge_setting": self.app.knowledge_setting,
            "model_setting": self.app.model_setting,
            "problem_optimization": False,
        }
        for field in ("model_id", "stt_model_id", "tts_model_id", "stt_model", "tts_model"):
            with self.subTest(field=field), self.assertRaises(NotFound404):
                self.create.insert_simple({**data, field: str(self.foreign.pk)})
        self.assertFalse(Application.objects.filter(name="Chat").exists())
        result = self.create.insert_simple({**data, "model_id": str(self.local.pk)})
        self.assertEqual(Application.objects.get(pk=result["id"]).model_id, self.local.pk)

    def test_workflow_create_checks_nested_agent_model(self):
        node = {"type": "ai-chat-node", "properties": {"node_data": {"model_id": str(self.foreign.pk)}}}
        loop = {"type": "loop-node", "properties": {"node_data": {"loop_body": {"nodes": [node]}}}}
        with self.assertRaises(NotFound404):
            self.create.insert_workflow(
                {"name": "Workflow", "folder_id": self.folder.pk, "work_flow": {"nodes": [loop]}}
            )
        self.assertFalse(Application.objects.filter(name="Workflow").exists())

    def test_workspace_and_system_edits_check_all_model_settings(self):
        foreign_id = str(self.foreign.pk)
        for change in (
            {"model_id": foreign_id},
            {"tts_model_id": foreign_id},
            {"stt_model_id": foreign_id},
            {"long_term_model_id": foreign_id},
            {"default_model_setting": {"LLM": {"model_id": foreign_id}}},
        ):
            for check_permissions in (True, False):
                with self.subTest(change=change, check_permissions=check_permissions), self.assertRaises(NotFound404):
                    self.operate.edit(change, check_bound_resource_permissions=check_permissions)
        self.app.refresh_from_db()
        self.assertIsNone(self.app.model_id)
        self.assertEqual(self.app.default_model_setting, {})

    def test_publish_rechecks_stored_model(self):
        Application.objects.filter(pk=self.app.pk).update(model_id=self.foreign.pk)
        with self.assertRaises(NotFound404):
            self.operate.publish({"publish_name": "v1"})
        self.assertFalse(ApplicationVersion.objects.filter(application=self.app).exists())

    def test_import_preserves_local_model_and_unbinds_unavailable_models(self):
        nodes = [
            {"type": "ai-chat-node", "properties": {"node_data": {"model_id": str(pk)}}}
            for pk in (self.local.pk, self.foreign.pk, uuid4())
        ]
        package = MKInstance(
            {
                **ApplicationSerializerModel(self.app).data,
                "name": "Imported",
                "type": "WORK_FLOW",
                "work_flow": {"nodes": nodes},
            },
            [],
            "v2",
            [],
        )
        upload = SimpleUploadedFile("application.mk", pickle.dumps(package))
        with patch("application.serializers.application.UserResourcePermissionSerializer.auth_resource"):
            self.create.import_({"file": upload, "folder_id": self.folder.pk}, False)

        imported = Application.objects.get(name="Imported")
        ids = [node["properties"]["node_data"]["model_id"] for node in imported.work_flow["nodes"]]
        self.assertEqual(ids, [str(self.local.pk), None, None])

    def test_agent_checks_model_resolved_from_workflow_data_before_provider_access(self):
        manager = Mock(workflow_type=WorkflowType.APPLICATION)
        manager.get_parameters.return_value = {"workspace_id": self.workspace}
        node = Node("agent", "ai-chat-node", 0, 0, {})
        agent = AIChatNode(node, manager, lambda _: {"model_id_type": "reference", "model_id_reference": ["input"]})
        for params in (None, {}):
            manager.get_reference_field.return_value = {
                "model_id": str(self.foreign.pk),
                "model_params_setting": params,
            }
            with (
                self.subTest(params=params),
                patch("models_provider.tools.get_model_credential") as form,
                patch("models_provider.tools.ModelManage.get_model") as cache,
                self.assertRaises(NotFound404),
            ):
                agent.execute()
            form.assert_not_called()
            cache.assert_not_called()

    def test_runtime_checks_workspace_before_model_cache_even_without_sharing(self):
        with (
            patch.dict(DatabaseModelManage.model_dict, {"get_authorized_model": None}),
            patch("models_provider.tools.ModelManage.get_model") as cache,
        ):
            self.assertEqual(get_model_by_id(self.local.pk, self.workspace), self.local)
            for model_id, workspace in (
                (self.foreign.pk, self.workspace),
                (self.shared.pk, self.workspace),
                (self.local.pk, None),
            ):
                with self.subTest(model_id=model_id, workspace=workspace), self.assertRaises(NotFound404):
                    get_model_instance_by_model_workspace_id(model_id, workspace)
            cache.assert_not_called()

    def test_only_shared_models_are_eligible_for_grants_and_revocation_takes_effect(self):
        grants = {self.shared.pk, self.foreign.pk}

        def authorized(queryset, workspace_id):
            self.assertEqual(workspace_id, self.workspace)
            return queryset.filter(pk__in=grants)

        with (
            patch.dict(DatabaseModelManage.model_dict, {"get_authorized_model": authorized}),
            patch("models_provider.tools.ModelManage.get_model") as cache,
        ):
            get_model_instance_by_model_workspace_id(self.shared.pk, self.workspace)
            cache.assert_called_once()
            grants.remove(self.shared.pk)
            for model in (self.shared, self.foreign):
                with self.subTest(model=model.name), self.assertRaises(NotFound404):
                    get_model_instance_by_model_workspace_id(model.pk, self.workspace)
            cache.assert_called_once()
