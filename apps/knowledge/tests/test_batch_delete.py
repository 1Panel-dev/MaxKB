from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase

from common.exception.app_exception import AppUnauthorizedFailed
from knowledge.models import Knowledge, KnowledgeFolder, KnowledgeScope
from knowledge.serializers.knowledge import KnowledgeBatchOperateSerializer
from knowledge.views.knowledge import get_knowledge_operation_object_batch
from system_manage.models.resource_mapping import ResourceMapping, ResourceType


class KnowledgeBatchDeleteTests(TestCase):
    def setUp(self):
        KnowledgeFolder.objects.get_or_create(id="default", defaults={"name": "Root"})
        self.local = Knowledge.objects.create(name="Local")
        self.foreign = Knowledge.objects.create(name="Other", workspace_id="other")
        self.shared = Knowledge.objects.create(name="Shared", scope=KnowledgeScope.SHARED)
        self.mapping = ResourceMapping.objects.create(
            source_type=ResourceType.APPLICATION,
            source_id=str(uuid4()),
            target_type=ResourceType.KNOWLEDGE,
            target_id=str(self.foreign.pk),
        )
        self.drop = self.enterContext(patch("knowledge.serializers.knowledge.drop_knowledge_index"))
        self.delete_vectors = self.enterContext(patch("knowledge.serializers.knowledge.delete_embedding_by_knowledge"))
        self.batch = KnowledgeBatchOperateSerializer(data={"workspace_id": "default"})

    def test_checks_every_id_before_removing_indexes_or_links(self):
        for other in (self.foreign, self.shared):
            ids = [str(self.local.pk), str(other.pk)]
            with self.subTest(name=other.name), self.assertRaises(AppUnauthorizedFailed):
                self.batch.batch_delete({"id_list": ids})
            self.assertEqual(get_knowledge_operation_object_batch(ids, "default")["name"], "[Local]")
        self.assertTrue(Knowledge.objects.filter(pk=self.local.pk).exists())
        self.assertTrue(ResourceMapping.objects.filter(pk=self.mapping.pk).exists())
        self.drop.assert_not_called()
        self.delete_vectors.assert_not_called()

    def test_valid_selection_cleans_each_knowledge_once(self):
        self.batch.batch_delete({"id_list": [str(self.local.pk)] * 2})
        self.assertFalse(Knowledge.objects.filter(pk=self.local.pk).exists())
        self.assertTrue(ResourceMapping.objects.filter(pk=self.mapping.pk).exists())
        self.drop.assert_called_once_with(knowledge_id=str(self.local.pk))
        self.delete_vectors.assert_called_once_with(str(self.local.pk))
