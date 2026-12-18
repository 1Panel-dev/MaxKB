"""Batch deletion must remove attachments, including compatible V2 PG objects."""

from io import BytesIO
from unittest.mock import MagicMock, patch
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from django.db import connection, transaction
from django.test import SimpleTestCase, TestCase

from common.exception.app_exception import AppApiException
from common.utils.common import get_sha256_hash
from knowledge.models import Document, DocumentResourceType, File, FileSourceType, Knowledge, Paragraph, ParagraphAsset
from knowledge.serializers.document import DocumentSerializers
from knowledge.services.document_cleanup import delete_document_data


class BatchDocumentCleanupTests(SimpleTestCase):
    @patch("knowledge.serializers.document.delete_document_data")
    @patch("knowledge.serializers.document.BatchSerializer")
    @patch("knowledge.serializers.document.QuerySet")
    def test_batch_deletion_validates_the_requested_document_or_image_type(self, query_set, batch_serializer, cleanup):
        document_ids = [str(uuid4()), str(uuid4())]
        knowledge_id = str(uuid4())
        locked = query_set.return_value.filter.return_value.select_for_update.return_value.order_by.return_value
        locked.values_list.return_value = document_ids
        for resource_type in DocumentResourceType.values:
            with self.subTest(resource_type=resource_type):
                serializer = DocumentSerializers.Batch(data={"workspace_id": "default", "knowledge_id": knowledge_id})
                with patch.object(serializer, "is_valid"):
                    result = DocumentSerializers.Batch.batch_delete.__wrapped__(
                        serializer, {"id_list": document_ids, "resource_type": resource_type}
                    )
                self.assertTrue(result)
                query_set.return_value.filter.assert_called_with(
                    id__in=document_ids, knowledge_id=knowledge_id, resource_type=resource_type
                )
                cleanup.assert_called_with(document_ids, knowledge_id=knowledge_id)

    @patch("knowledge.serializers.document.delete_document_data")
    @patch("knowledge.serializers.document.BatchSerializer")
    @patch("knowledge.serializers.document.QuerySet")
    def test_resource_type_mismatch_rejects_the_entire_batch(self, query_set, batch_serializer, cleanup):
        document_ids = [str(uuid4()), str(uuid4())]
        locked = query_set.return_value.filter.return_value.select_for_update.return_value.order_by.return_value
        locked.values_list.return_value = document_ids[:1]
        serializer = DocumentSerializers.Batch(data={"workspace_id": "default", "knowledge_id": str(uuid4())})
        with patch.object(serializer, "is_valid"), self.assertRaises(AppApiException):
            DocumentSerializers.Batch.batch_delete.__wrapped__(
                serializer, {"id_list": document_ids, "resource_type": DocumentResourceType.IMAGE}
            )
        cleanup.assert_not_called()

    @patch("knowledge.serializers.document.delete_document_data")
    @patch("knowledge.serializers.document.BatchSerializer")
    def test_deletes_only_validated_documents_using_the_complete_cleanup(self, batch_serializer, cleanup):
        document_id = str(uuid4())
        serializer = MagicMock()
        serializer.validate_document_ids.return_value = [document_id]
        request = {"id_list": [document_id]}

        result = DocumentSerializers.Batch.batch_delete.__wrapped__(serializer, request)

        self.assertTrue(result)
        serializer.is_valid.assert_called_once_with(raise_exception=True)
        serializer.validate_document_ids.assert_called_once_with(request, lock=True)
        cleanup.assert_called_once_with([document_id], knowledge_id=serializer.initial_data["knowledge_id"])

    @patch("knowledge.serializers.document.delete_document_data")
    @patch("knowledge.serializers.document.BatchSerializer")
    def test_invalid_document_scope_does_not_delete_files(self, batch_serializer, cleanup):
        serializer = MagicMock()
        serializer.validate_document_ids.side_effect = AppApiException(500, "document belongs to another knowledge")

        with self.assertRaises(AppApiException):
            DocumentSerializers.Batch.batch_delete.__wrapped__(serializer, {"id_list": [str(uuid4())]})

        cleanup.assert_not_called()


class BatchDocumentCleanupDatabaseTests(TestCase):
    def test_batch_changes_reject_mixed_knowledge_before_modifying_any_document(self):
        knowledge = Knowledge.objects.create(name="Selected")
        other = Knowledge.objects.create(name="Other")
        documents = [Document.objects.create(knowledge=k, name="Guide", char_length=0) for k in (knowledge, other)]
        scope = {"workspace_id": knowledge.workspace_id, "knowledge_id": str(knowledge.id)}
        ids = [str(document.id) for document in documents]
        batch = DocumentSerializers.Batch(data=scope)
        migration = DocumentSerializers.Migrate(
            data={**scope, "target_knowledge_id": str(other.id), "document_id_list": ids}
        )
        for action in (
            lambda: batch.batch_delete({"id_list": ids}),
            lambda: batch.batch_edit_hit_handling({"id_list": ids, "hit_handling_method": "directly_return"}),
            migration.migrate,
        ):
            with self.subTest(action=action), self.assertRaises(AppApiException):
                action()
        for document in documents:
            saved = Document.objects.get(id=document.id)
            self.assertEqual(saved.knowledge_id, document.knowledge_id)
            self.assertEqual(saved.hit_handling_method, document.hit_handling_method)

    @patch("knowledge.services.document_cleanup.delete_embedding_by_document_list")
    def test_deletion_preserves_a_foreign_file_referenced_in_metadata(self, delete_vectors):
        knowledge = Knowledge.objects.create(name="Selected")
        other = Knowledge.objects.create(name="Other")
        file = File(file_name="other.txt", source_type=FileSourceType.KNOWLEDGE, source_id=str(other.id))
        File.objects.bulk_create([file])
        selected = Document.objects.create(
            knowledge=knowledge, name="Guide", char_length=0, meta={"source_file_id": str(file.id)}
        )
        batch = DocumentSerializers.Batch(
            data={"workspace_id": knowledge.workspace_id, "knowledge_id": str(knowledge.id)}
        )
        batch.batch_delete({"id_list": [str(selected.id)]})
        self.assertTrue(File.objects.filter(pk=file.id, source_id=str(other.id)).exists())
        self.assertFalse(Document.objects.filter(pk=selected.id).exists())

    def create_file(self, document, name, content):
        # Construct a V2 fixture directly; V3 File.save no longer writes PG objects.
        archive = BytesIO()
        with ZipFile(archive, "w", ZIP_DEFLATED) as zipped:
            zipped.writestr(name, content)
        compressed = archive.getvalue()
        file_hash = get_sha256_hash(content)
        shared = File.objects.filter(storage_type="pg", sha256_hash=file_hash).first()
        if shared:
            loid = shared.loid
        else:
            with connection.cursor() as cursor:
                cursor.execute("SELECT lo_from_bytea(0, %s)", [compressed])
                loid = cursor.fetchone()[0]
        file = File(
            file_name=name,
            source_type=FileSourceType.DOCUMENT,
            source_id=str(document.id),
            storage_type="pg",
            loid=loid,
            sha256_hash=file_hash,
            file_size=len(compressed),
            meta={"original_size": len(content)},
        )
        File.objects.bulk_create([file])
        return file

    def large_object_exists(self, loid):
        with connection.cursor() as cursor:
            cursor.execute("SELECT EXISTS(SELECT 1 FROM pg_largeobject_metadata WHERE oid=%s)", [loid])
            return cursor.fetchone()[0]

    @patch("knowledge.services.document_cleanup.delete_embedding_by_document_list")
    def test_sync_cleanup_skips_a_document_moved_since_the_snapshot(self, delete_vectors):
        knowledge = Knowledge.objects.create(name="Snapshot")
        other = Knowledge.objects.create(name="Target")
        moved = Document.objects.create(knowledge=knowledge, name="Moved", char_length=0)
        source = self.create_file(moved, "kept.txt", b"retained")
        Document.objects.filter(id=moved.id).update(knowledge=other)

        self.assertEqual(delete_document_data([moved.id], knowledge_id=knowledge.id), [])

        delete_vectors.assert_not_called()
        self.assertTrue(Document.objects.filter(id=moved.id, knowledge=other).exists())
        self.assertTrue(File.objects.filter(id=source.id, source_id=str(moved.id)).exists())

    @patch("knowledge.services.document_cleanup.delete_embedding_by_document_list")
    def test_foreign_metadata_and_assets_cannot_inherit_document_files(self, delete_vectors):
        knowledge = Knowledge.objects.create(name="Owner")
        other = Knowledge.objects.create(name="Unrelated")
        owned = Document.objects.create(knowledge=knowledge, name="Owner", char_length=0)
        source = self.create_file(owned, "source.txt", b"source")
        image = self.create_file(owned, "image.png", b"image")
        unrelated = Document.objects.create(
            knowledge=other, name="Other", char_length=0, meta={"source_file_id": str(source.id)}
        )
        paragraph = Paragraph.objects.create(knowledge=other, document=unrelated, content="Other")
        ParagraphAsset.objects.create(knowledge=other, document=unrelated, paragraph=paragraph, file=image)

        delete_document_data([owned.id])

        self.assertFalse(File.objects.filter(id__in=[source.id, image.id]).exists())
        self.assertTrue(Document.objects.filter(id=unrelated.id).exists())

    def test_shared_source_record_moves_to_remaining_document_until_last_deletion(self):
        knowledge = Knowledge.objects.create(name="shared source", desc="")
        documents = [
            Document.objects.create(knowledge=knowledge, name=name, char_length=0)
            for name in ("first", "second", "retained")
        ]
        source = self.create_file(documents[0], "shared.pdf", b"shared PDF bytes")
        Document.objects.filter(id__in=[document.id for document in documents]).update(
            meta={"source_file_id": str(source.id)}
        )

        with patch("knowledge.services.document_cleanup.delete_embedding_by_document_list"):
            delete_document_data([str(document.id) for document in documents[:2]])

            source.refresh_from_db()
            self.assertEqual((source.source_type, source.source_id), (FileSourceType.DOCUMENT, str(documents[2].id)))
            self.assertEqual(source.get_bytes(), b"shared PDF bytes")
            self.assertEqual(File.objects.count(), 1)
            delete_document_data([str(documents[2].id)])

        self.assertFalse(File.objects.filter(id=source.id).exists())
        self.assertFalse(self.large_object_exists(source.loid))

    def test_deleting_non_owner_keeps_shared_source_with_its_existing_document(self):
        knowledge = Knowledge.objects.create(name="shared source", desc="")
        owner = Document.objects.create(knowledge=knowledge, name="owner", char_length=0)
        selected = Document.objects.create(knowledge=knowledge, name="selected", char_length=0)
        source = self.create_file(owner, "shared.pdf", b"shared PDF bytes")
        Document.objects.filter(id=selected.id).update(meta={"source_file_id": str(source.id)})

        with patch("knowledge.services.document_cleanup.delete_embedding_by_document_list"):
            delete_document_data([str(selected.id)])

        source.refresh_from_db()
        self.assertEqual(source.source_id, str(owner.id))
        self.assertEqual(source.get_bytes(), b"shared PDF bytes")

    def test_document_file_referenced_by_another_paragraph_is_retained_until_last_deletion(self):
        knowledge = Knowledge.objects.create(name="shared image", desc="")
        selected = Document.objects.create(knowledge=knowledge, name="selected", char_length=0)
        retained = Document.objects.create(knowledge=knowledge, name="retained", char_length=0)
        image = self.create_file(selected, "shared.png", b"shared image bytes")
        paragraphs = [
            Paragraph.objects.create(knowledge=knowledge, document=document, content=f"![image](./oss/file/{image.id})")
            for document in (selected, retained)
        ]
        for paragraph in paragraphs:
            ParagraphAsset.objects.create(
                knowledge=knowledge, document_id=paragraph.document_id, paragraph=paragraph, file=image
            )

        with patch("knowledge.services.document_cleanup.delete_embedding_by_document_list"):
            delete_document_data([str(selected.id)])

            image.refresh_from_db()
            self.assertEqual((image.source_type, image.source_id), (FileSourceType.PARAGRAPH, str(paragraphs[1].id)))
            self.assertEqual(image.get_bytes(), b"shared image bytes")
            self.assertTrue(ParagraphAsset.objects.filter(document=retained, file=image).exists())
            delete_document_data([str(retained.id)])

        self.assertFalse(File.objects.filter(id=image.id).exists())
        self.assertFalse(self.large_object_exists(image.loid))

    def test_rollback_restores_shared_file_ownership(self):
        knowledge = Knowledge.objects.create(name="shared rollback", desc="")
        selected = Document.objects.create(knowledge=knowledge, name="selected", char_length=0)
        retained = Document.objects.create(knowledge=knowledge, name="retained", char_length=0)
        source = self.create_file(selected, "shared.pdf", b"shared PDF bytes")
        Document.objects.filter(id__in=[selected.id, retained.id]).update(meta={"source_file_id": str(source.id)})

        with (
            patch("knowledge.services.document_cleanup.delete_embedding_by_document_list"),
            self.assertRaisesRegex(RuntimeError, "rollback"),
            transaction.atomic(),
        ):
            delete_document_data([str(selected.id)])
            source.refresh_from_db()
            self.assertEqual(source.source_id, str(retained.id))
            raise RuntimeError("rollback")

        source.refresh_from_db()
        self.assertEqual(source.source_id, str(selected.id))
        self.assertEqual(source.get_bytes(), b"shared PDF bytes")
        self.assertTrue(Document.objects.filter(id=selected.id).exists())

    def test_batch_deletion_cleans_images_and_preserves_shared_pg_bytes(self):
        knowledge = Knowledge.objects.create(name="cleanup test", desc="")
        selected = Document.objects.create(knowledge=knowledge, name="selected", char_length=0)
        retained = Document.objects.create(knowledge=knowledge, name="retained", char_length=0)
        unique_bytes = uuid4().bytes
        source = self.create_file(selected, "guide.txt", b"source" + unique_bytes)
        image = self.create_file(selected, "image.png", b"shared image" + unique_bytes)
        retained_image = self.create_file(retained, "image.png", b"shared image" + unique_bytes)
        private_image = self.create_file(selected, "private.png", b"private image" + unique_bytes)
        selected.meta = {"source_file_id": str(source.id)}
        selected.save(update_fields=["meta"])
        paragraph = Paragraph.objects.create(
            knowledge=knowledge,
            document=selected,
            content=f"![image](/admin/oss/file/{image.id})",
        )
        ParagraphAsset.objects.create(knowledge=knowledge, document=selected, paragraph=paragraph, file=image)
        self.assertEqual(image.loid, retained_image.loid)
        serializer = DocumentSerializers.Batch(data={"knowledge_id": str(knowledge.id)})

        with patch("knowledge.services.document_cleanup.delete_embedding_by_document_list"):
            DocumentSerializers.Batch.batch_delete.__wrapped__(
                serializer, {"id_list": [str(selected.id)]}, with_valid=False
            )

        self.assertFalse(Document.objects.filter(id=selected.id).exists())
        self.assertFalse(File.objects.filter(source_type=FileSourceType.DOCUMENT, source_id=str(selected.id)).exists())
        self.assertFalse(Paragraph.objects.filter(document_id=selected.id).exists())
        self.assertFalse(ParagraphAsset.objects.filter(document_id=selected.id).exists())
        self.assertTrue(Document.objects.filter(id=retained.id).exists())
        self.assertTrue(File.objects.filter(id=retained_image.id).exists())
        self.assertFalse(self.large_object_exists(source.loid))
        self.assertFalse(self.large_object_exists(private_image.loid))
        self.assertTrue(self.large_object_exists(retained_image.loid))
        self.assertEqual(retained_image.get_bytes(), b"shared image" + unique_bytes)

    def test_batch_deletion_rollback_restores_document_files_and_pg_bytes(self):
        knowledge = Knowledge.objects.create(name="rollback test", desc="")
        document = Document.objects.create(knowledge=knowledge, name="selected", char_length=0)
        source = self.create_file(document, "guide.txt", b"source bytes")
        image = self.create_file(document, "image.png", b"image bytes")
        document.meta = {"source_file_id": str(source.id)}
        document.save(update_fields=["meta"])
        paragraph = Paragraph.objects.create(knowledge=knowledge, document=document, content="paragraph")
        asset = ParagraphAsset.objects.create(knowledge=knowledge, document=document, paragraph=paragraph, file=image)
        serializer = DocumentSerializers.Batch(data={"knowledge_id": str(knowledge.id)})

        with (
            patch("knowledge.services.document_cleanup.delete_embedding_by_document_list"),
            self.assertRaisesRegex(RuntimeError, "rollback"),
            transaction.atomic(),
        ):
            DocumentSerializers.Batch.batch_delete.__wrapped__(
                serializer, {"id_list": [str(document.id)]}, with_valid=False
            )
            self.assertFalse(Document.objects.filter(pk=document.pk).exists())
            self.assertFalse(self.large_object_exists(source.loid))
            self.assertFalse(self.large_object_exists(image.loid))
            raise RuntimeError("rollback")

        self.assertTrue(Document.objects.filter(pk=document.pk).exists())
        self.assertTrue(Paragraph.objects.filter(pk=paragraph.pk).exists())
        self.assertTrue(ParagraphAsset.objects.filter(pk=asset.pk).exists())
        source.refresh_from_db()
        image.refresh_from_db()
        self.assertEqual(source.get_bytes(), b"source bytes")
        self.assertEqual(image.get_bytes(), b"image bytes")
