"""Large ZIP imports use the existing text and edited-preview request formats."""

from io import BytesIO
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from common.exception.app_exception import AppApiException
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import ValidationError

from knowledge.models import (
    AssetProcessStatus,
    Document,
    File,
    FileSourceType,
    Knowledge,
    KnowledgeFolder,
    Paragraph,
    ParagraphAsset,
    ProblemParagraphMapping,
    State,
    Status,
    TaskType,
)
from knowledge.serializers.document import DocumentSerializers
from knowledge.services.embedding_recovery import EMBEDDING_GENERATION
from knowledge.tasks import import_text_documents


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class BackgroundDocumentImportTests(TestCase):
    def setUp(self):
        folder = KnowledgeFolder.objects.create(id=str(uuid4()), name="Imports")
        self.knowledge = Knowledge.objects.create(name="Archive", folder=folder)
        self.user_id = str(uuid4())
        self.scope = {"workspace_id": "default", "knowledge_id": str(self.knowledge.id), "user_id": self.user_id}
        self.source = File(file_name="guides.ZIP", meta={"user_id": self.user_id})
        self.payload = {"file_id_list": [str(self.source.id)]}
        self.queue = self.enterContext(patch("knowledge.tasks.import_text_documents.delay"))
        self.embed = self.enterContext(patch("celery_once.QueueOnce.apply_async"))
        self.read = self.enterContext(patch.object(File, "get_bytes"))
        self.enterContext(patch("knowledge.models.knowledge.is_seaweedfs_enabled", return_value=True))
        self.enterContext(patch("knowledge.models.knowledge.get_bucket", return_value="test"))
        self.client_s3 = self.enterContext(patch("knowledge.models.knowledge.get_s3_client")).return_value
        self.enterContext(patch("knowledge.serializers.document.IMPORT_BATCH_SIZE", 2))
        self.enterContext(patch("knowledge.services.document_import.IMPORT_BATCH_SIZE", 2))
        self.archive(3)

    def submit(self):
        return DocumentSerializers.Create(data=self.scope).save_text(self.payload)

    def run_job(self):
        return import_text_documents.run(*self.queue.call_args.args)

    def archive(self, count):
        buffer = BytesIO()
        with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("__MACOSX/metadata.md", "ignored")
            for index in range(count):
                archive.writestr(
                    f"docs/{index}.md", f"# First\n![chart](../images/{index}.png)\n# Second\nAnswer {index}"
                )
                archive.writestr(f"images/{index}.png", f"image {index}")
        self.read.return_value = buffer.getvalue()
        self.source.save(buffer.getvalue())
        self.client_s3.reset_mock()

    def test_direct_import_publishes_each_batch_before_reading_the_next_images(self):
        self.assertEqual(self.source.meta["zip_markdown_count"], 3)
        self.assertEqual(self.submit(), [])
        self.read.assert_not_called()
        self.assertFalse(Document.objects.filter(knowledge=self.knowledge).exists())
        with self.assertRaises(AppApiException):
            self.submit()
        self.queue.assert_called_once()
        batches = []

        def put_image(**kwargs):
            batches.append(Document.objects.filter(knowledge=self.knowledge).count())

        self.client_s3.put_object.side_effect = put_image
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.run_job(), 3)
            self.embed.assert_not_called()
        self.read.assert_called_once()
        self.assertEqual(batches, [0, 0, 2])
        documents = list(Document.objects.filter(knowledge=self.knowledge).order_by("name"))
        self.assertEqual([doc.name for doc in documents], ["docs/0.md", "docs/1.md", "docs/2.md"])
        self.assertEqual({call.args[0][0] for call in self.embed.call_args_list}, {str(doc.id) for doc in documents})
        self.assertTrue(all(EMBEDDING_GENERATION in call.kwargs["headers"] for call in self.embed.call_args_list))
        for doc in documents:
            self.assertEqual(Status(doc.status)[TaskType.EMBEDDING], State.PENDING)
            source = File.objects.get(id=doc.meta["source_file_id"])
            self.assertEqual(source.oss_key, self.source.oss_key)
            self.assertEqual((source.source_type, source.source_id), (FileSourceType.DOCUMENT, str(doc.id)))
            paragraphs = list(Paragraph.objects.filter(document=doc).order_by("position"))
            self.assertEqual([p.position for p in paragraphs], [1, 2])
            asset = ParagraphAsset.objects.get(document=doc)
            self.assertEqual(asset.file.source_id, str(paragraphs[0].id))
            self.assertEqual(asset.process_status, AssetProcessStatus.SKIPPED)
            image = next(block for block in paragraphs[0].content_schema if block["type"] == "image")
            self.assertEqual(image["asset_id"], str(asset.id))
        with self.assertRaises(AppApiException):
            self.submit()

    def test_old_uploads_without_counts_still_queue_large_archives(self):
        File.objects.filter(id=self.source.id).update(meta={"user_id": self.user_id})
        self.assertEqual(self.submit(), [])
        self.queue.assert_called_once()
        self.assertEqual(self.run_job(), 3)

    def test_mixed_upload_keeps_text_files_and_processes_each_source_once(self):
        text = File(file_name="other.txt", meta={"user_id": self.user_id})
        text.save(b"Separate document")
        self.payload["file_id_list"].append(str(text.id))
        self.read.side_effect = [self.read.return_value, b"Separate document"]
        self.assertEqual(self.submit(), [])
        self.assertEqual(self.run_job(), 4)
        self.assertEqual(self.read.call_count, 2)
        paragraph = Paragraph.objects.get(knowledge=self.knowledge, document__name=text.file_name)
        self.assertEqual(paragraph.content, "Separate document")
        self.assertEqual(paragraph.document.meta["source_file_id"], str(text.id))

    def test_small_archive_still_returns_created_documents(self):
        self.archive(2)
        with patch.object(DocumentSerializers.Operate, "refresh"):
            documents = self.submit()
        self.assertEqual({document["name"] for document in documents}, {"docs/0.md", "docs/1.md"})
        self.queue.assert_not_called()

    def test_link_from_a_later_member_keeps_an_earlier_markdown_file_as_an_attachment(self):
        buffer = BytesIO()
        with ZipFile(buffer, "w") as archive:
            archive.writestr("docs/guide.md", "attachment")
            archive.writestr("docs/faq.md", "question")
            archive.writestr("index.md", "[Read more](docs/guide.md)")
        self.read.return_value = buffer.getvalue()
        self.assertEqual(self.submit(), [])
        self.assertEqual(self.run_job(), 2)
        self.assertSetEqual(
            set(Document.objects.filter(knowledge=self.knowledge).values_list("name", flat=True)),
            {"docs/faq.md", "index.md"},
        )
        paragraph = Paragraph.objects.get(knowledge=self.knowledge, document__name="index.md")
        self.assertIn("[Read more](./oss/file/", paragraph.content)

    def test_preview_keeps_edits_and_questions_without_reparsing_or_publishing_content(self):
        drafts = [
            {
                "name": f"edited-{index}.md",
                "source_file_id": str(self.source.id),
                "doc_strategy": {"index": {"title_as_question": True}},
                "paragraphs": [
                    {"title": "Heading", "content": "    edited text\n", "problem_list": [{"content": "Why?"}]}
                ],
            }
            for index in range(3)
        ]
        batch = DocumentSerializers.Batch(data=self.scope)
        drafts[1]["paragraphs"][0]["problem_list"] = [{"content": "Heading"}]
        self.assertEqual(batch.batch_save(drafts), [])
        self.assertNotIn("edited text", str(self.queue.call_args))
        with self.assertRaises(AppApiException):
            batch.batch_save(drafts)
        self.assertEqual(self.run_job(), 3)
        self.read.assert_not_called()
        paragraph = Paragraph.objects.get(knowledge=self.knowledge, document__name="edited-0.md")
        self.assertEqual(paragraph.content, "    edited text\n")
        self.assertEqual(
            dict(ProblemParagraphMapping.objects.filter(paragraph=paragraph).values_list("problem__content", "meta")),
            {"Heading": {"index_source": "paragraph_title"}, "Why?": {}},
        )
        self.assertEqual(
            ProblemParagraphMapping.objects.get(document__name="edited-1.md", knowledge=self.knowledge).meta, {}
        )

    def test_duplicate_images_share_storage_but_keep_distinct_file_ids(self):
        first, second, third, fourth = [File(file_name="logo.png") for _ in range(4)]
        File.save_new_files([(first, b"logo"), (second, b"logo")])
        File.save_new_files([(third, b"logo"), (fourth, b"other")])
        self.assertEqual(self.client_s3.put_object.call_count, 2)
        self.assertEqual(File.objects.filter(meta__seaweedfs_key=first.oss_key).count(), 3)
        self.assertNotEqual(first.oss_key, fourth.oss_key)

    def test_failed_image_batch_cleans_up_only_its_own_objects(self):
        self.client_s3.put_object.side_effect = [None, RuntimeError("storage failed")]
        with patch("knowledge.services.file_cleanup.get_s3_client", return_value=self.client_s3):
            with self.assertRaisesRegex(RuntimeError, "storage failed"):
                File.save_new_files([(File(), b"first"), (File(), b"second")])
        first_key = self.client_s3.put_object.call_args_list[0].kwargs["Key"]
        self.client_s3.delete_object.assert_called_once_with(Bucket="test", Key=first_key)
        self.assertFalse(File.objects.filter(meta__seaweedfs_key=first_key).exists())

    def test_invalid_or_unowned_sources_are_rejected_before_queueing_and_checked_again_in_worker(self):
        with self.assertRaises(ValidationError):
            DocumentSerializers.Create(data=self.scope).save_text(
                {**self.payload, "doc_strategy": {"split": {"limit": 1}}}
            )
        self.queue.assert_not_called()
        self.submit()
        File.objects.filter(id=self.source.id).update(meta={"user_id": str(uuid4())})
        with self.assertRaises(AppApiException):
            self.run_job()
        with self.assertRaises(AppApiException):
            self.submit()
        self.queue.assert_called_once()
        self.read.assert_not_called()

    def test_failed_dispatch_can_be_retried_and_failed_batch_keeps_committed_documents(self):
        self.queue.side_effect = RuntimeError("broker unavailable")
        with self.assertRaises(RuntimeError):
            self.submit()
        self.queue.side_effect = None
        self.submit()
        self.client_s3.put_object.side_effect = [None, None, RuntimeError("storage failed")]
        with self.captureOnCommitCallbacks(execute=True), self.assertRaisesRegex(RuntimeError, "storage failed"):
            self.run_job()
        self.assertEqual(Document.objects.filter(knowledge=self.knowledge).count(), 2)
        self.assertEqual(self.embed.call_count, 2)

    def test_shared_source_and_paragraph_queries_do_not_grow_per_document(self):
        def save_batch(size):
            instances = [
                {
                    "name": f"{index}.md",
                    "source_file_id": str(self.source.id),
                    "doc_strategy": {"index": {"title_as_question": True}},
                    "paragraphs": [{"title": "Shared title", "content": "body"}],
                }
                for index in range(size)
            ]
            with CaptureQueriesContext(connection) as queries, self.captureOnCommitCallbacks(execute=True):
                DocumentSerializers.Batch(data=self.scope).import_batch(instances)
            return len(queries)

        save_batch(1)
        self.assertEqual(save_batch(2), save_batch(50))
