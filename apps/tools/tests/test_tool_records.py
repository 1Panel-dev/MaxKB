from unittest.mock import patch

from django.test import TestCase

from application.workflow.nodes.reply_node.reply_node import ReplyNode
from knowledge.models.knowledge_action import State
from tools.models import Tool, ToolRecord, ToolType, ToolWorkflowVersion
from tools.serializers.tool import ToolSerializer
from trigger.handler.impl.task.tool_task import execute
from trigger.models import Trigger, TriggerTask


class NestedToolRecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.child = Tool.objects.create(name="get_weather_info", workspace_id="weather-workspace")
        cls.parent = Tool.objects.create(
            name="get_city_weather", workspace_id=cls.child.workspace_id, tool_type=ToolType.WORKFLOW
        )
        cls.record = ToolRecord.objects.create(
            tool=cls.child,
            workspace_id=cls.child.workspace_id,
            source_type="TOOL",
            source_id=cls.parent.id,
            state=State.SUCCESS,
            meta={"input": {"city": "Hangzhou"}, "output": {"weather": "sunny"}},
        )

    def get_records(self, **filters):
        return ToolSerializer.ToolRecord(
            data={"tool_id": str(self.child.id), "workspace_id": self.child.workspace_id, **filters}
        ).get_tool_records(1, 20)["records"]

    def test_nested_execution_identifies_parent_tool(self):
        records = self.get_records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["source_type"], "TOOL")
        self.assertEqual(records[0]["source_name"], self.parent.name)
        self.assertEqual(records[0]["source_id"], str(self.parent.id))

    def test_search_matches_parent_tool_name_and_type(self):
        records = self.get_records(source_name="city_weather", source_type="TOOL")
        self.assertEqual([record["id"] for record in records], [str(self.record.id)])
        self.assertEqual(self.get_records(source_name=self.child.name), [])
        self.assertEqual(self.get_records(source_type="APPLICATION"), [])
        self.assertEqual(self.get_records(workspace_id="other-workspace"), [])

    @patch("tools.serializers.tool.cache.get", return_value=None)
    def test_nested_code_tool_detail_keeps_inputs_and_outputs(self, cache_get):
        detail = ToolSerializer.ToolRecord.Operate(
            data={"id": str(self.record.id), "tool_id": str(self.child.id), "workspace_id": self.child.workspace_id}
        ).one()
        self.assertEqual(detail["meta"], self.record.meta)
        self.assertEqual(detail["source_type"], "TOOL")
        self.assertEqual(detail["source_id"], self.parent.id)


class TriggerWorkflowToolRecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tool = Tool.objects.create(name="Workflow", workspace_id="test-workspace", tool_type=ToolType.WORKFLOW)
        trigger = Trigger.objects.create(
            name="Scheduled run", workspace_id=cls.tool.workspace_id, trigger_type="SCHEDULED"
        )
        task = TriggerTask.objects.create(trigger=trigger, source_type="TOOL", source_id=cls.tool.id, parameter={})
        cls.task = {"id": task.id, "trigger": trigger.id, "source_id": cls.tool.id, "parameter": {}}
        ToolWorkflowVersion.objects.create(
            tool=cls.tool,
            workspace_id=cls.tool.workspace_id,
            work_flow={
                "nodes": [
                    {"id": node, "type": node, "x": 0, "y": 0, "properties": {"stepName": node}}
                    for node in ("tool-base-node", "tool-start-node", "reply-node")
                ],
                "edges": [
                    {
                        "id": "start-reply",
                        "type": "edge",
                        "sourceNodeId": "tool-start-node",
                        "sourceAnchorId": "tool-start-node_right",
                        "targetNodeId": "reply-node",
                    }
                ],
            },
        )

    def run_and_read_record(self):
        execute(self.tool, self.task)
        [record] = ToolSerializer.ToolRecord(
            data={"workspace_id": self.tool.workspace_id, "tool_id": str(self.tool.id), "source_type": "TRIGGER"}
        ).get_tool_records(1, 20)["records"]
        with patch("tools.serializers.tool.cache.get", return_value=None):
            detail = ToolSerializer.ToolRecord.Operate(
                data={"workspace_id": self.tool.workspace_id, "tool_id": str(self.tool.id), "id": record["id"]}
            ).one()
        self.assertEqual(detail["meta"]["details"], record["meta"]["details"])
        return record

    def test_completed_workflow_records_its_nodes(self):
        record = self.run_and_read_record()
        self.assertEqual(record["state"], State.SUCCESS)
        self.assertEqual([node["node_id"] for node in record["meta"]["details"]], ["tool-start-node", "reply-node"])

    @patch.object(ReplyNode, "execute", side_effect=ValueError("reply failed"))
    def test_failed_workflow_keeps_completed_and_failed_nodes(self, _execute):
        record = self.run_and_read_record()
        self.assertEqual(record["state"], State.FAILURE)
        start, reply = record["meta"]["details"]
        self.assertEqual(start["status"], "SUCCESS")
        self.assertEqual(reply["status"], "FAIL")
        self.assertEqual(reply["err_message"], "reply failed")
        self.assertEqual(record["meta"]["err_message"], "Error: reply failed")
