import pickle
from unittest.mock import patch
from uuid import uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase

from application.models import Application, ApplicationFolder
from application.serializers.application import (
    ApplicationSerializer,
    ApplicationSerializerModel,
    MKInstance,
    validate_application_bindings,
)
from common.exception.app_exception import AppApiException
from users.models import User


class ApplicationBindingTests(SimpleTestCase):
    @patch("application.serializers.application.get_authorized_application_ids", return_value=[])
    def test_nested_application_node_checks_single_reference(self, authorized):
        node = {"type": "application-node", "properties": {"node_data": {"application_id": "child"}}}
        loop = {"type": "loop-node", "properties": {"node_data": {"loop_body": {"nodes": [node]}}}}
        with self.assertRaises(AppApiException):
            validate_application_bindings("author", "workspace", {"work_flow": {"nodes": [loop]}})
        authorized.assert_called_once_with("author", "workspace", ["child"])


class ApplicationImportBindingTests(TestCase):
    def setUp(self):
        self.folder = ApplicationFolder.objects.create(id="import", name="Apps", workspace_id="target")
        user = User.objects.create(username="import-test")
        self.serializer = ApplicationSerializer(
            data={"user_id": str(user.id), "workspace_id": self.folder.workspace_id}
        )
        self.enterContext(patch("application.serializers.application.UserResourcePermissionSerializer.auth_resource"))

    def import_workflow(self, nodes, edges):
        parent = Application(name="Parent", type="WORK_FLOW", work_flow={"nodes": nodes, "edges": edges})
        package = MKInstance(ApplicationSerializerModel(parent).data, [], "v2", [])
        upload = SimpleUploadedFile("application.mk", pickle.dumps(package))
        return self.serializer.import_({"file": upload, "folder_id": self.folder.pk}, False)

    def test_import_keeps_child_nodes_as_unavailable_placeholders(self):
        def child(node_id):
            return {
                "id": node_id,
                "type": "application-node",
                "properties": {
                    "stepName": "Child",
                    "status": 200,
                    "node_data": {
                        "application_id": str(uuid4()),
                        "question_reference_address": ["start-node", "question"],
                    },
                },
            }

        nested = {"nodes": [child("nested")], "edges": []}
        loop = {"id": "loop", "type": "loop-node", "properties": {"node_data": {"loop_body": nested}}}
        edges = [{"sourceNodeId": "direct", "targetNodeId": "loop"}]
        result = self.import_workflow([child("direct"), loop], edges)

        imported = Application.objects.get(workspace_id=self.folder.workspace_id)
        self.assertEqual(result["work_flow"], imported.work_flow)
        self.assertEqual(imported.work_flow["edges"], edges)
        direct, loop = imported.work_flow["nodes"]
        nested = loop["properties"]["node_data"]["loop_body"]["nodes"][0]
        for node, node_id in ((direct, "direct"), (nested, "nested")):
            self.assertEqual(node["id"], node_id)
            self.assertEqual(node["type"], "application-node")
            properties = node["properties"]
            self.assertEqual(properties["stepName"], "Child")
            self.assertEqual(properties["status"], 500)
            self.assertFalse(properties["node_data"].get("application_id"))
            self.assertEqual(properties["node_data"]["question_reference_address"], ["start-node", "question"])

    def test_import_still_checks_ai_chat_application_bindings(self):
        agent = {"type": "ai-chat-node", "properties": {"node_data": {"application_ids": [str(uuid4())]}}}
        with self.assertRaises(AppApiException) as caught:
            self.import_workflow([agent], [])
        self.assertEqual(caught.exception.code, 403)
        self.assertFalse(Application.objects.filter(workspace_id=self.folder.workspace_id).exists())


class ToolBindingTests(SimpleTestCase):
    @patch("common.utils.workflow_reference.get_authorized_tool_ids", return_value=["shared"])
    def test_batch_requires_every_reference(self, authorized):
        from common.utils.workflow_reference import require_workflow_tools

        with self.assertRaises(AppApiException):
            require_workflow_tools(["shared", "restricted"], "actor", "workspace")
        authorized.assert_called_once_with("actor", "workspace", ["shared", "restricted"])


class McpBindingTests(SimpleTestCase):
    @patch(
        "application.workflow.nodes.ai_chat_node.tools.mcp.require_workflow_tools",
        side_effect=AppApiException(403, "denied"),
    )
    def test_resolving_mcp_config_requires_the_workflow_actor(self, authorize):
        from application.workflow.nodes.ai_chat_node.tools.mcp import get_referenced_mcp_tools

        with self.assertRaises(AppApiException):
            get_referenced_mcp_tools(["tool"], {"workflow_user_id": "actor", "workspace_id": "team"})
        authorize.assert_called_once_with(["tool"], "actor", "team")


class DatasourceAuthorizationTests(SimpleTestCase):
    @patch("knowledge.serializers.knowledge_workflow.get_node_class")
    @patch("knowledge.serializers.knowledge_workflow.Knowledge.objects.filter")
    def test_only_the_builtin_form_method_is_dispatched(self, knowledge, get_node):
        from knowledge.serializers.knowledge_workflow import KnowledgeWorkflowSerializer

        knowledge.return_value.values_list.return_value.first.return_value = "team"
        identifier = "00000000-0000-0000-0000-000000000001"
        data = {
            "knowledge_id": identifier,
            "user_id": identifier,
            "type": "local",
            "id": "data-source-local-node",
            "params": {},
        }
        with self.assertRaises(AppApiException):
            KnowledgeWorkflowSerializer.Datasource(data={**data, "function_name": "other"}).action()
        get_node.assert_not_called()
        KnowledgeWorkflowSerializer.Datasource(data={**data, "function_name": "get_form_list"}).action()
        get_node.return_value.get_form_list.assert_called_once_with()


class WorkflowExportScopeTests(TestCase):
    def test_export_checks_each_workspace_before_loading_nested_contents(self):
        from common.auth.struct.auth import Auth
        from common.utils.workflow_reference import get_exportable_tools
        from tools.models import Tool, ToolFolder, ToolScope, ToolType, ToolWorkflow

        user = User.objects.create(username="export-test", role="ADMIN")
        folder, _ = ToolFolder.objects.get_or_create(id="default", defaults={"name": "default"})
        local = Tool.objects.create(name="local", folder=folder, workspace_id="alpha", tool_type=ToolType.WORKFLOW)
        shared = Tool.objects.create(name="shared", folder=folder, workspace_id="None", scope=ToolScope.SHARED)
        foreign = Tool.objects.create(name="foreign", folder=folder, workspace_id="bravo")
        with patch("common.utils.workflow_reference.get_auth", return_value=Auth({"ADMIN"}, {})):
            result = get_exportable_tools({"tool_ids": [str(local.id), str(shared.id)]}, "alpha", user.id)
            self.assertEqual([item.id for item in result], [local.id])
            ToolWorkflow.objects.create(
                tool=local,
                workspace_id="alpha",
                work_flow={
                    "nodes": [{"type": "tool-lib-node", "properties": {"node_data": {"tool_lib_id": str(foreign.id)}}}]
                },
            )
            with self.assertRaises(AppApiException):
                get_exportable_tools({"tool_ids": [str(local.id)]}, "alpha", user.id)
