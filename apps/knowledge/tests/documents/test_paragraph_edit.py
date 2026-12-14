from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from knowledge.models import Document, Knowledge, KnowledgeFolder, LocalState, Paragraph
from knowledge.serializers.document import DocumentSerializers
from knowledge.serializers.paragraph import ParagraphSerializers


class ParagraphEditTests(TestCase):
    def test_document_list_reflects_edits_even_when_character_count_is_unchanged(self):
        KnowledgeFolder.objects.get_or_create(id="default", defaults={"name": "Root"})
        knowledge = Knowledge.objects.create(name="Knowledge")
        document = Document.objects.create(knowledge=knowledge, name="Edited", char_length=3)
        other = Document.objects.create(knowledge=knowledge, name="Unchanged", char_length=0)
        paragraph = Paragraph.objects.create(knowledge=knowledge, document=document, content="Old")
        Paragraph.objects.create(
            knowledge=knowledge, document=document, content="Deleted", local_state=LocalState.DELETED
        )
        scope = {"workspace_id": "default", "knowledge_id": str(knowledge.id)}
        operation = ParagraphSerializers.Operate(
            data={**scope, "document_id": str(document.id), "paragraph_id": str(paragraph.id)}
        )
        previous = timezone.now() - timedelta(days=1)
        Document.objects.filter(pk=other.pk).update(update_time=previous)

        for edit, length in [({"content": "New"}, 3), ({"title": "Title"}, 3), ({"content": "Longer"}, 6)]:
            with self.subTest(edit=edit), patch("knowledge.serializers.paragraph.embedding_by_paragraph"):
                Document.objects.filter(pk=document.pk).update(update_time=previous - timedelta(days=1))
                operation.edit(edit)

                page = DocumentSerializers.Query(data={**scope, "order_by": "-update_time"}).page(1, 10)
                edited, unchanged = page["records"]
                self.assertEqual(str(edited["id"]), str(document.id))
                self.assertGreater(edited["update_time"], previous)
                self.assertEqual(edited["create_time"], document.create_time)
                self.assertEqual(edited["char_length"], length)
                self.assertEqual(str(unchanged["id"]), str(other.id))
                self.assertEqual(unchanged["update_time"], previous)
