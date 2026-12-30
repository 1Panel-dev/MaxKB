from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
from uuid import uuid4

from celery_once import AlreadyQueued, QueueOnce
from django.db import connection, connections, transaction
from django.test import TestCase, TransactionTestCase

from knowledge.models import Document, Knowledge, KnowledgeFolder, Paragraph
from knowledge.services.embedding_recovery import EMBEDDING_GENERATION
from knowledge.task import embedding


class EmbeddingDispatchTests(TestCase):
    def setUp(self):
        self.knowledge = Knowledge.objects.create(name="Dispatch", desc="")
        self.model_id = str(uuid4())
        self.delete = self.enterContext(patch.object(embedding.ListenerManagement, "delete_embedding_by_knowledge"))
        self.drop = self.enterContext(patch.object(embedding, "drop_knowledge_index"))
        self.publish = self.enterContext(patch.object(QueueOnce, "apply_async"))
        self.logger = self.enterContext(patch.object(embedding, "maxkb_logger"))

    def document(self, status="2210", generation=None):
        meta = {EMBEDDING_GENERATION: generation} if generation else {}
        doc = Document.objects.create(knowledge=self.knowledge, name="test", char_length=1, status=status, meta=meta)
        Paragraph.objects.create(knowledge=self.knowledge, document=doc, content="p", status=status)
        return doc

    def run_knowledge(self):
        embedding.embedding_by_knowledge.run(str(self.knowledge.id), self.model_id)

    def test_batch_passes_generation_without_per_document_queries(self):
        docs = [self.document(generation=version) for version in (None, "recovered", "next")]
        with self.assertNumQueries(1):
            self.run_knowledge()
        self.assertEqual(self.publish.call_count, len(docs))
        headers = {call.args[0][0]: call.kwargs["headers"] for call in self.publish.call_args_list}
        self.assertEqual(headers, {d.id: {EMBEDDING_GENERATION: d.meta.get(EMBEDDING_GENERATION)} for d in docs})

    def test_one_failure_does_not_skip_later_documents_and_is_visible_to_the_parent(self):
        docs = [self.document() for _ in range(3)]
        self.publish.side_effect = [AlreadyQueued(30), OSError("broker unavailable"), None]
        with self.assertRaisesRegex(RuntimeError, "1 document"):
            self.run_knowledge()
        self.assertEqual(self.publish.call_count, 3)
        failed_id = self.publish.call_args_list[1].args[0][0]
        for doc in docs:
            doc.refresh_from_db()
            status = "2213" if doc.id == failed_id else "2210"
            self.assertEqual(doc.status, status)
            self.assertEqual(doc.paragraph_set.get().status, status)
            if doc.id == failed_id:
                self.assertEqual(doc.status_meta["aggs"], [{"status": "2213", "count": 1}])
        self.assertIn(str(failed_id), str(self.logger.exception.call_args_list))

    def test_failure_only_marks_waiting_paragraphs_and_preserves_other_task_bits(self):
        doc = self.document()
        for status in ("2211", "2212", "2214"):
            Paragraph.objects.create(knowledge=self.knowledge, document=doc, content="p", status=status)
        self.publish.side_effect = OSError("broker unavailable")
        with self.assertRaises(RuntimeError):
            self.run_knowledge()
        doc.refresh_from_db()
        self.assertEqual(doc.status, "2213")
        self.assertCountEqual(doc.paragraph_set.values_list("status", flat=True), ["2213", "2211", "2212", "2214"])

    def test_dispatch_continues_after_failed_batch(self):
        Document.objects.bulk_create(
            [Document(knowledge=self.knowledge, name="doc", char_length=0, status="nnn0") for _ in range(501)]
        )
        self.publish.side_effect = [OSError("broker unavailable"), *([None] * 500)]
        with self.assertRaisesRegex(RuntimeError, "1 document"):
            self.run_knowledge()
        self.assertEqual(self.publish.call_count, 501)
        self.assertEqual(Document.objects.filter(knowledge=self.knowledge, status="nnn3").count(), 1)

    def test_already_queued_is_not_a_failure(self):
        doc = self.document()
        self.publish.side_effect = AlreadyQueued(30)
        self.run_knowledge()
        doc.refresh_from_db()
        self.assertEqual(doc.status, "2210")
        self.assertEqual(doc.paragraph_set.get().status, "2210")
        self.logger.exception.assert_not_called()

    def test_failure_does_not_overwrite_newer_generation_or_cancellation(self):
        recovered = self.document(generation="old")
        cancelled = self.document(status="2214")
        active = self.document(status="2211")

        def fail_publish(*args, **kwargs):
            Document.objects.filter(id=recovered.id).update(meta={EMBEDDING_GENERATION: "new"})
            raise OSError("broker unavailable")

        self.publish.side_effect = fail_publish
        with self.assertRaises(RuntimeError):
            self.run_knowledge()
        for doc in (recovered, cancelled, active):
            self.assertEqual(Document.objects.get(id=doc.id).status, doc.status)
            self.assertEqual(doc.paragraph_set.get().status, doc.status)

    def test_preparation_failure_marks_pending_work_in_this_knowledge_only(self):
        doc = self.document()
        untouched = self.document()
        other = Knowledge.objects.create(name="other", desc="")
        Document.objects.filter(id=untouched.id).update(knowledge=other)
        self.drop.side_effect = ValueError("index unavailable")
        with self.assertRaisesRegex(ValueError, "index unavailable"):
            self.run_knowledge()
        self.publish.assert_not_called()
        doc.refresh_from_db()
        untouched.refresh_from_db()
        self.assertEqual(doc.status, "2213")
        self.assertEqual(doc.paragraph_set.get().status, "2213")
        self.assertEqual(untouched.status, "2210")
        self.assertEqual(untouched.paragraph_set.get().status, "2210")

    def test_explicit_document_batch_limits_failure_to_requested_ids(self):
        doc, untouched = self.document(status="nnnn"), self.document()
        self.publish.side_effect = OSError("broker unavailable")
        with self.assertRaisesRegex(RuntimeError, "1 document"):
            embedding.embedding_by_document_list.run([str(doc.id), str(uuid4())], self.model_id)
        self.publish.assert_called_once()
        doc.refresh_from_db()
        untouched.refresh_from_db()
        self.assertEqual(doc.status, "nnn3")
        self.assertEqual(doc.paragraph_set.get().status, "nnn3")
        self.assertEqual(untouched.status, "2210")


class ConcurrentEmbeddingDispatchTests(TransactionTestCase):
    def test_failure_waits_for_pending_state_to_commit(self):
        KnowledgeFolder.objects.get_or_create(id="default", defaults={"name": "Root"})
        knowledge = Knowledge.objects.create(name="Questions", desc="")
        document = Document.objects.create(knowledge=knowledge, name="First", char_length=1, status="2222")
        paragraph = Paragraph.objects.create(knowledge=knowledge, document=document, content="text", status="2222")
        ready = Event()

        def fail_delivery():
            try:
                connection.ensure_connection()
                ready.set()
                embedding._fail_pending_embeddings(Document.objects.filter(pk=document.id), {document.id: None})
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                Document.objects.filter(pk=document.id).update(status="2220")
                Paragraph.objects.filter(pk=paragraph.id).update(status="2220")
                future = pool.submit(fail_delivery)
                self.assertTrue(ready.wait(timeout=5))
                # Publishing can reach the worker while the request still holds the document lock.
                with self.assertRaises(TimeoutError):
                    future.result(timeout=0.2)
            future.result(timeout=5)
        document.refresh_from_db()
        paragraph.refresh_from_db()
        self.assertEqual((document.status, paragraph.status), ("2223", "2223"))
