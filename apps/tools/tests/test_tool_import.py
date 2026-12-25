import pickle
from unittest.mock import patch
from uuid import uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from common.auth.struct.auth import Auth
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.exception.app_exception import AppApiException
from tools.models import Tool, ToolFolder, ToolScope, ToolWorkflow
from tools.serializers.tool import ToolInstance, ToolSerializer
from users.models import User


class WorkflowToolImportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="workflow-import")
        self.folder = ToolFolder.objects.create(id="target", name="Tools", workspace_id="target")
        self.enterContext(patch("common.utils.workflow_reference.get_auth", return_value=Auth({"USER:w:target"}, {})))
        self.enterContext(patch("system_manage.serializers.user_resource_permission.clear_user_permission_cache"))

    def import_workflow(self, workflow):
        tool = {
            "name": "Parent",
            "desc": "",
            "code": "",
            "input_field_list": [],
            "tool_type": "WORKFLOW",
            "work_flow": workflow,
        }
        upload = SimpleUploadedFile("parent.tool", pickle.dumps(ToolInstance(tool, "v2")))
        return ToolSerializer.Import(data={"file": upload, "user_id": self.user.id, "workspace_id": "target"}).import_()

    def test_missing_shared_tool_keeps_node_and_edges_without_cached_binding(self):
        missing = str(uuid4())
        data = {"scope": "SHARED", "tool_lib_id": missing, "id": missing, "code": "cached", "init_params": {}}
        node = {"id": "tool", "type": "tool-workflow-lib-node", "properties": {"node_data": data, "status": 200}}
        edges = [{"sourceNodeId": "start", "targetNodeId": "tool"}]
        result = self.import_workflow({"nodes": [node], "edges": edges})

        saved = ToolWorkflow.objects.get(tool_id=result["id"]).work_flow
        self.assertEqual(saved["edges"], edges)
        self.assertEqual(saved["nodes"][0]["id"], "tool")
        self.assertEqual(saved["nodes"][0]["properties"], {"node_data": {"scope": "SHARED"}, "status": 500})

    def test_nested_tool_lists_keep_only_authorized_references(self):
        allowed = Tool.objects.create(name="Allowed", folder=self.folder, workspace_id="None", scope=ToolScope.SHARED)
        revoked = Tool.objects.create(name="Revoked", folder=self.folder, workspace_id="None", scope=ToolScope.SHARED)
        with patch.dict(
            DatabaseModelManage.model_dict, {"get_authorized_tool": lambda qs, ws: qs.filter(pk=allowed.pk)}
        ):
            ids = [str(revoked.id), str(allowed.id), str(uuid4())]
            chat = {"type": "ai-chat-node", "properties": {"node_data": {"tool_ids": ids}}}
            loop = {"type": "loop-node", "properties": {"node_data": {"loop_body": {"nodes": [chat]}}}}
            result = self.import_workflow({"nodes": [loop]})

        body = result["work_flow"]["nodes"][0]["properties"]["node_data"]["loop_body"]
        self.assertEqual(body["nodes"][0]["properties"]["node_data"]["tool_ids"], [str(allowed.id)])

    def test_import_cannot_disguise_an_existing_private_tool_as_shared(self):
        private = Tool.objects.create(name="Private", folder=self.folder, workspace_id="target")
        data = {"scope": "SHARED", "tool_lib_id": str(private.id)}
        with self.assertRaises(AppApiException) as error:
            self.import_workflow({"nodes": [{"type": "tool-lib-node", "properties": {"node_data": data}}]})
        self.assertEqual(error.exception.code, 403)
        self.assertFalse(Tool.objects.filter(name="Parent", workspace_id="target").exists())
