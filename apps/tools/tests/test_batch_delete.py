from uuid import uuid4

from django.test import TestCase

from common.exception.app_exception import AppUnauthorizedFailed
from tools.models import Tool, ToolFolder, ToolRecord, ToolScope
from tools.serializers.tool import ToolBatchOperateSerializer
from tools.views.tool import get_tool_operation_object_batch


class ToolBatchDeleteTests(TestCase):
    def setUp(self):
        ToolFolder.objects.get_or_create(id="default", defaults={"name": "Root"})
        self.local = Tool.objects.create(name="Local")
        self.other = Tool.objects.create(name="Other", workspace_id="other")
        self.shared = Tool.objects.create(name="Shared", scope=ToolScope.SHARED)
        self.records = [ToolRecord.objects.create(tool=tool, source_id=uuid4()) for tool in (self.local, self.other)]
        self.batch = ToolBatchOperateSerializer(data={"workspace_id": "default"})

    def test_rejects_mixed_workspace_or_shared_selection_before_cleanup(self):
        for other in (self.other, self.shared):
            ids = [str(self.local.pk), str(other.pk)]
            with self.subTest(name=other.name), self.assertRaises(AppUnauthorizedFailed):
                self.batch.batch_delete({"id_list": ids})
            self.assertEqual(get_tool_operation_object_batch(ids, "default")["name"], "[Local]")
        self.assertTrue(Tool.objects.filter(pk=self.local.pk).exists())
        self.assertEqual(ToolRecord.objects.filter(pk__in=[r.pk for r in self.records]).count(), 2)

    def test_local_deletion_preserves_other_tool_records(self):
        self.batch.batch_delete({"id_list": [str(self.local.pk)]})
        self.assertFalse(Tool.objects.filter(pk=self.local.pk).exists())
        self.assertFalse(ToolRecord.objects.filter(pk=self.records[0].pk).exists())
        self.assertTrue(ToolRecord.objects.filter(pk=self.records[1].pk).exists())
