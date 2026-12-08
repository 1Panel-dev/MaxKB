from uuid import uuid4

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from application.models import Application, ApplicationFolder, ApplicationTypeChoices
from application.serializers.application import ApplicationOperateSerializer
from application.serializers.common import update_resource_mapping_by_application
from knowledge.models import Knowledge, KnowledgeFolder
from models_provider.models import Model
from system_manage.models.resource_mapping import ResourceMapping, ResourceType
from tools.models import Tool, ToolFolder


class WorkflowResourceMappingTests(TestCase):
    def setUp(self):
        folder = ApplicationFolder.objects.create(id="mapping-test", name="Applications")
        self.application = Application.objects.create(
            name="Agent", type=ApplicationTypeChoices.WORK_FLOW, folder=folder
        )
        self.source_id = str(self.application.id)
        self.mappings = ResourceMapping.objects.filter(source_type=ResourceType.APPLICATION, source_id=self.source_id)

    def test_save_only_registers_existing_targets_of_each_type(self):
        model = Model.objects.create(name="LLM")
        child = Application.objects.create(name="Child", folder=self.application.folder)
        tool_folder = ToolFolder.objects.create(id="mapping-test", name="Tools")
        tool = Tool.objects.create(name="Tool", folder=tool_folder)
        missing_id = str(uuid4())
        self.application.work_flow = {
            "nodes": [
                {
                    "type": "ai-chat-node",
                    "properties": {
                        "node_data": {
                            "model_id": str(model.id),
                            "tool_ids": [str(tool.id), missing_id],
                            "application_ids": [str(child.id), missing_id],
                        }
                    },
                },
                {"type": "intent-node", "properties": {"node_data": {"model_id": missing_id}}},
                {"type": "question-node", "properties": {"node_data": {"model_id": "invalid-id"}}},
                {"type": "search-document-node", "properties": {"node_data": {"knowledge_id_list": [str(tool.id)]}}},
                {"type": "search-knowledge-node", "properties": {"node_data": {"knowledge_id_list": None}}},
            ]
        }
        self.application.default_model_setting = {"LLM": {"model_id": str(model.id)}}
        self.application.save()

        with CaptureQueriesContext(connection) as queries:
            update_resource_mapping_by_application(self.source_id)

        # 一次读取工作流，一次批量核对四类目标。
        reads = [query["sql"] for query in queries if query["sql"].lstrip("(").startswith("SELECT")]
        self.assertEqual(len(reads), 2, reads)

        self.assertCountEqual(
            self.mappings.values_list("target_type", "target_id"),
            [
                (ResourceType.MODEL, str(model.id)),
                (ResourceType.TOOL, str(tool.id)),
                (ResourceType.APPLICATION, str(child.id)),
            ],
        )

    def test_resave_keeps_existing_hidden_knowledge_and_removes_missing_knowledge(self):
        folder = KnowledgeFolder.objects.create(id="mapping-test", name="Knowledge")
        knowledge = Knowledge.objects.create(name="Existing knowledge", folder=folder)
        for target_id in (str(knowledge.id), str(uuid4())):
            ResourceMapping.objects.create(
                source_type=ResourceType.APPLICATION,
                source_id=self.source_id,
                target_type=ResourceType.KNOWLEDGE,
                target_id=target_id,
            )

        retained = ApplicationOperateSerializer.get_application_knowledge_mapping([], [], self.source_id)
        update_resource_mapping_by_application(self.source_id, retained)

        self.assertEqual(list(self.mappings.values_list("target_id", flat=True)), [str(knowledge.id)])
