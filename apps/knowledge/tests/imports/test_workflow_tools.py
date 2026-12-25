from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from common.auth.struct.auth import Auth
from knowledge.models import Knowledge, KnowledgeFolder, KnowledgeType, KnowledgeWorkflow
from knowledge.serializers.knowledge import KnowledgeSerializer
from system_manage.models.resource_mapping import ResourceMapping
from tools.models import Tool, ToolFolder, ToolScope, ToolType, ToolWorkflow
from users.models import User


class KnowledgeWorkflowToolImportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="knowledge-import")
        self.enterContext(patch("common.utils.workflow_reference.get_auth", return_value=Auth({"ADMIN"}, {})))
        self.enterContext(patch("system_manage.serializers.user_resource_permission.clear_user_permission_cache"))
        KnowledgeFolder.objects.get_or_create(id="default", defaults={"name": "Knowledge"})
        ToolFolder.objects.get_or_create(id="default", defaults={"name": "Tools"})
        KnowledgeFolder.objects.create(id="target", name="Knowledge", workspace_id="target")
        ToolFolder.objects.create(id="target", name="Tools", workspace_id="target")

        knowledge = Knowledge.objects.create(name="Source", type=KnowledgeType.WORKFLOW)
        self.shared = Tool.objects.create(
            name="Shared", scope=ToolScope.SHARED, workspace_id="None", tool_type=ToolType.WORKFLOW
        )
        child = Tool.objects.create(name="Child", tool_type=ToolType.WORKFLOW)
        ToolWorkflow.objects.create(tool=child, work_flow={"nodes": [self.node(self.shared)]})
        KnowledgeWorkflow.objects.create(
            knowledge=knowledge, work_flow={"nodes": [self.node(child), self.node(self.shared)]}
        )
        source = KnowledgeSerializer.Operate(
            data={"knowledge_id": knowledge.id, "workspace_id": knowledge.workspace_id, "user_id": self.user.id}
        )
        self.bundle = source.export_knowledge().content

    @staticmethod
    def node(tool):
        return {
            "type": "tool-workflow-lib-node",
            "properties": {"status": 200, "node_data": {"tool_lib_id": str(tool.id), "scope": tool.scope}},
        }

    def import_bundle(self, is_import_tool):
        result = KnowledgeSerializer.ImportKnowledge(
            data={"user_id": self.user.id, "workspace_id": "target", "folder_id": "target"}
        ).import_knowledge(SimpleUploadedFile("knowledge.zip", self.bundle), is_import_tool)
        return KnowledgeWorkflow.objects.get(knowledge_id=result["knowledge_id"], workspace_id="target")

    def test_missing_shared_tool_is_detached_in_both_knowledge_and_imported_child(self):
        self.shared.delete()
        workflow = self.import_bundle(is_import_tool=True)

        child = Tool.objects.get(workspace_id="target")
        child_node, shared_node = workflow.work_flow["nodes"]
        self.assertEqual(child_node["properties"]["node_data"]["tool_lib_id"], str(child.id))
        for node in (shared_node, child.workflow.work_flow["nodes"][0]):
            self.assertEqual(node["properties"]["status"], 500)
            self.assertNotIn("tool_lib_id", node["properties"]["node_data"])
        mappings = ResourceMapping.objects.filter(source_id=workflow.knowledge_id, target_type="TOOL")
        self.assertEqual(list(mappings.values_list("target_id", flat=True)), [str(child.id)])

    def test_skipped_child_and_unapproved_shared_tool_do_not_block_knowledge_import(self):
        workflow = self.import_bundle(is_import_tool=False)

        self.assertFalse(Tool.objects.filter(workspace_id="target").exists())
        self.assertFalse(ResourceMapping.objects.filter(source_id=workflow.knowledge_id, target_type="TOOL").exists())
        for node in workflow.work_flow["nodes"]:
            self.assertEqual(node["properties"]["status"], 500)
            self.assertNotIn("tool_lib_id", node["properties"]["node_data"])
