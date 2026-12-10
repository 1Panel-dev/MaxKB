import pickle
from unittest.mock import Mock, patch
from uuid import uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from application.models import Application, ApplicationFolder, ApplicationVersion
from application.serializers.application import (
    ApplicationOperateSerializer,
    ApplicationSerializer,
    ApplicationSerializerModel,
    MKInstance,
)
from application.workflow.common import Node, WorkflowType
from application.workflow.nodes.ai_chat_node.ai_chat_node import AIChatNode
from common.auth.struct.auth import Auth, Principal
from common.constants.authentication_type import UserType
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.exception.app_exception import BadRequest400, NotFound404
from maxkb.const import CONFIG
from models_provider.models import Model
from models_provider.tools import get_model_by_id, get_model_instance_by_model_workspace_id
from users.models import User


class ApplicationModelWorkspaceTests(TestCase):
    workspace = "workspace-a"

    @classmethod
    def setUpTestData(cls):
        cls.folder = ApplicationFolder.objects.create(id="model-access", name="Apps", workspace_id=cls.workspace)
        cls.local = Model.objects.create(name="local", workspace_id=cls.workspace)
        cls.foreign = Model.objects.create(name="private", workspace_id="workspace-b")
        cls.shared = Model.objects.create(name="shared", workspace_id="None")
        cls.app = Application.objects.create(name="Agent", folder=cls.folder, workspace_id=cls.workspace)
        cls.user = User.objects.create(username="model-editor")

    def setUp(self):
        actor = {"user_id": str(self.user.pk), "workspace_id": self.workspace}
        self.create = ApplicationSerializer(data=actor)
        self.operate = ApplicationOperateSerializer(data={**actor, "application_id": str(self.app.id)})
        self.client = APIClient()
        self.client.force_authenticate(
            Principal(self.user.pk, UserType.SYSTEM_USER, self.user), Auth({f"WORKSPACE_MANAGE:w:{self.workspace}"}, {})
        )
        self.path = f"{CONFIG.get_admin_path()}/api/workspace/{self.workspace}/application/{self.app.pk}"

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
                with self.subTest(change=change, check_permissions=check_permissions), self.assertRaises(BadRequest400):
                    self.operate.edit(change, check_bound_resource_permissions=check_permissions)
        self.app.refresh_from_db()
        self.assertIsNone(self.app.model_id)
        self.assertEqual(self.app.default_model_setting, {})

    def test_publish_rechecks_stored_model(self):
        Application.objects.filter(pk=self.app.pk).update(model_id=self.foreign.pk)
        with self.assertRaises(NotFound404):
            self.operate.publish({"publish_name": "v1"})
        self.assertFalse(ApplicationVersion.objects.filter(application=self.app).exists())

    @staticmethod
    def node(node_type, **data):
        return {
            "id": node_type,
            "type": node_type,
            "x": 0,
            "y": 0,
            "properties": {"stepName": node_type, "node_data": data},
        }

    def test_save_and_publish_ignore_obsolete_models_but_check_selected_default(self):
        missing = str(uuid4())
        defaults = {"LLM": {"model_id": str(self.local.pk)}, "TTS": {"model_id": missing}}
        llm = self.node("llm-node", model_id_type="default", model_id=missing)
        loop = self.node("loop-node", loop_type="NUMBER", number=1, loop_body={"nodes": [llm], "edges": []})
        graph = {"nodes": [self.node("start-node"), loop], "edges": []}
        Application.objects.filter(pk=self.app.pk).update(
            type="WORK_FLOW", work_flow=graph, default_model_setting=defaults
        )
        self.enterContext(patch.object(ApplicationOperateSerializer, "list_knowledge", return_value=[]))
        self.enterContext(patch("application.serializers.application.schedule_extract_long_term_memory.delay"))

        # Direct publish reads the stored draft, even if the editor has not been opened.
        self.operate.publish({"publish_name": "v1"})
        version = ApplicationVersion.objects.get(application=self.app)
        body = version.work_flow["nodes"][1]["properties"]["node_data"]["loop_body"]
        self.assertIsNone(body["nodes"][0]["properties"]["node_data"]["model_id"])
        self.assertIsNone(version.default_model_setting["TTS"]["model_id"])
        self.assertEqual(version.default_model_setting["LLM"], defaults["LLM"])
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, graph)

        # The editor submits both the graph and defaults immediately before publishing.
        response = self.client.put(self.path, {"work_flow": graph, "default_model_setting": defaults}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, version.work_flow)
        self.assertEqual(self.app.default_model_setting, version.default_model_setting)
        Application.objects.filter(pk=self.app.pk).update(
            default_model_setting={"LLM": {"model_id": str(self.foreign.pk)}}
        )
        with self.assertRaises(NotFound404):
            self.operate.publish({"publish_name": "v2"})
        self.assertEqual(ApplicationVersion.objects.filter(application=self.app).count(), 1)

    def test_metadata_edit_preserves_models_and_stored_workflow(self):
        graph = {"nodes": [self.node("llm-node", model_id=str(uuid4()))], "edges": []}
        Application.objects.filter(pk=self.app.pk).update(type="WORK_FLOW", work_flow=graph, stt_model=self.local)
        with patch.object(ApplicationOperateSerializer, "list_knowledge", return_value=[]):
            response = self.client.put(self.path, {"desc": "Updated description"}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.app.refresh_from_db()
        self.assertEqual(self.app.desc, "Updated description")
        self.assertEqual(self.app.work_flow, graph)
        self.assertEqual(self.app.stt_model_id, self.local.pk)

    def test_publish_resolves_base_speech_default_and_discards_inactive_selections(self):
        missing = str(uuid4())
        base = self.node(
            "base-node",
            name="Agent",
            desc="",
            prologue="",
            stt_model_enable=True,
            stt_model_id_type="default",
            stt_model_id=missing,
            tts_model_enable=True,
            tts_type="BROWSER",
            tts_model_id=missing,
        )
        referenced = self.node(
            "llm-node", model_id_type="reference", model_id_reference=["input", "model"], model_id=missing
        )
        graph = {"nodes": [self.node("start-node"), base, referenced], "edges": []}
        defaults = {"STT": {"model_id": str(self.local.pk), "model_params_setting": {"language": "zh"}}}
        Application.objects.filter(pk=self.app.pk).update(
            type="WORK_FLOW", work_flow=graph, default_model_setting=defaults
        )
        with patch.object(self.operate, "list_knowledge", return_value=[]):
            self.operate.publish({"publish_name": "v1"})
        version = ApplicationVersion.objects.get(application=self.app)
        self.assertEqual(version.stt_model_id, self.local.pk)
        self.assertEqual(version.stt_model_params_setting, {"language": "zh"})
        self.assertIsNone(version.tts_model_id)
        self.assertIsNone(version.work_flow["nodes"][2]["properties"]["node_data"]["model_id"])

    def test_publish_checks_active_and_fallback_node_bindings(self):
        for selector in ({}, {"model_id_type": "default"}, {"model_id_type": "reference", "model_id_reference": []}):
            node = self.node("ai-chat-node", model_id=str(self.foreign.pk), **selector)
            Application.objects.filter(pk=self.app.pk).update(
                type="WORK_FLOW", work_flow={"nodes": [node], "edges": []}
            )
            with self.subTest(selector=selector), self.assertRaises(NotFound404):
                self.operate.publish({"publish_name": "v1"})
        self.assertFalse(ApplicationVersion.objects.filter(application=self.app).exists())

    def test_simple_settings_report_unavailable_model_and_accept_replacement(self):
        Application.objects.filter(pk=self.app.pk).update(model=self.local)
        response = self.client.put(self.path, {"model_id": str(uuid4()), "desc": "Unsaved"}, format="json")
        self.assertEqual((response.status_code, response.json()["code"]), (400, 400))
        self.assertTrue(response.json()["message"])
        self.app.refresh_from_db()
        self.assertEqual(self.app.model_id, self.local.pk)
        self.assertNotEqual(self.app.desc, "Unsaved")
        with (
            patch.object(ApplicationOperateSerializer, "list_knowledge", return_value=[]),
            patch("application.serializers.application.schedule_extract_long_term_memory.delay"),
        ):
            response = self.client.put(self.path, {"model_id": str(self.local.pk), "desc": "Saved"}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.app.refresh_from_db()
        self.assertEqual(self.app.desc, "Saved")

    def test_speech_endpoints_report_unavailable_configuration_before_provider_access(self):
        Application.objects.filter(pk=self.app.pk).update(stt_model_enable=True, tts_model_enable=True)
        with patch("models_provider.tools.ModelManage.get_model") as provider:
            responses = [
                self.client.post(self.path + "/speech_to_text", {"file": SimpleUploadedFile("audio.wav", b"audio")}),
                self.client.post(self.path + "/text_to_speech", {"text": "Hello"}, format="json"),
                self.client.post(self.path + "/play_demo_text", {"tts_model_id": str(self.foreign.pk)}, format="json"),
            ]
            for response in responses:
                self.assertEqual((response.status_code, response.json()["code"]), (400, 400))
            provider.assert_not_called()
            Application.objects.filter(pk=self.app.pk).update(stt_model=self.local)
            provider.return_value.speech_to_text.return_value = "Heard"
            response = self.client.post(
                self.path + "/speech_to_text", {"file": SimpleUploadedFile("audio.wav", b"audio")}
            )
            self.assertEqual((response.status_code, response.json()["data"]), (200, "Heard"))

    def test_existing_workflow_draft_can_be_opened_and_saved_after_model_disappears(self):
        missing = str(uuid4())
        agent = {"id": "agent", "type": "ai-chat-node", "properties": {"node_data": {"model_id": missing}}}
        loop = {"id": "loop", "type": "loop-node", "properties": {"node_data": {"loop_body": {"nodes": [agent]}}}}
        base = {"id": "base-node", "type": "base-node", "properties": {"node_data": {"stt_model_id": ""}}}
        defaults = {"LLM": {"model_id": str(self.foreign.pk)}, "TTS": {"model_id": str(self.local.pk)}}
        Application.objects.filter(pk=self.app.pk).update(
            type="WORK_FLOW", work_flow={"nodes": [base, loop]}, default_model_setting=defaults
        )
        with (
            patch.object(self.operate, "list_knowledge", return_value=[]),
            patch("application.serializers.application.schedule_extract_long_term_memory.delay"),
        ):
            detail = self.operate.one()
            self.app.refresh_from_db()
            self.assertEqual(self.app.default_model_setting, defaults)
            body = detail["work_flow"]["nodes"][1]["properties"]["node_data"]["loop_body"]
            self.assertIsNone(body["nodes"][0]["properties"]["node_data"]["model_id"])
            self.assertFalse(detail["default_model_setting"]["LLM"].get("model_id"))
            self.assertEqual(detail["default_model_setting"]["TTS"], defaults["TTS"])
            self.operate.edit(
                {"work_flow": detail["work_flow"], "default_model_setting": detail["default_model_setting"]}
            )
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, detail["work_flow"])
        self.assertEqual(self.app.default_model_setting, detail["default_model_setting"])
        self.assertIsNone(self.app.stt_model_id)

    def test_model_lost_while_editing_reports_affected_node_and_default_without_saving(self):
        Application.objects.filter(pk=self.app.pk).update(type="WORK_FLOW")
        node = {
            "id": "agent",
            "type": "ai-chat-node",
            "properties": {"stepName": "Contract review", "node_data": {"model_id": str(uuid4())}},
        }
        with self.assertRaises(BadRequest400) as caught:
            self.operate.edit(
                {"work_flow": {"nodes": [node]}, "default_model_setting": {"LLM": {"model_id": str(self.foreign.pk)}}}
            )
        self.assertEqual(caught.exception.status_code, 400)
        self.assertIn("Contract review", str(caught.exception.message))
        self.assertIn("LLM", str(caught.exception.message))
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, {})
        self.assertEqual(self.app.default_model_setting, {})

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
