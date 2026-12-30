from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from celery_once import AlreadyQueued
from django.db import connection, connections, transaction
from django.test import TestCase, TransactionTestCase

from common.event.listener_manage import ListenerManagement
from common.exception.app_exception import AppApiException
from knowledge.models import Document, Knowledge, KnowledgeFolder, Paragraph, State, TaskType
from knowledge.serializers.document import DocumentSerializers
from knowledge.task import generate


class GenerationStatusTests(TestCase):
    def setUp(self):
        self.knowledge = Knowledge.objects.create(name="Questions", desc="")
        self.document = Document.objects.create(knowledge=self.knowledge, name="Document", char_length=1, status="2202")
        self.paragraph = self.add_paragraph("2202")
        self.model = self.enterContext(patch.object(generate, "get_llm_model"))
        self.model.return_value.invoke.return_value = SimpleNamespace(content="<question>Why?</question>")
        self.enterContext(patch.object(generate, "maxkb_logger"))

    def add_paragraph(self, status):
        return Paragraph.objects.create(knowledge=self.knowledge, document=self.document, content="text", status=status)

    def run_document(self, states=None):
        generate.generate_related_by_document_id.run(
            self.document.id, "model", {}, "{data}", states, knowledge_id=self.knowledge.id
        )

    def run_selected(self, *paragraphs):
        generate.generate_related_by_paragraph_id_list.run(
            self.document.id, [p.id for p in paragraphs], "model", {}, "{data}", knowledge_id=self.knowledge.id
        )

    def assert_status(self, document_status, *paragraph_statuses):
        self.document.refresh_from_db()
        self.assertEqual(self.document.status, document_status)
        self.assertCountEqual(self.document.paragraph_set.values_list("status", flat=True), paragraph_statuses)
        self.assertEqual(
            {entry["status"]: entry["count"] for entry in self.document.status_meta["aggs"]},
            {status: paragraph_statuses.count(status) for status in paragraph_statuses},
        )

    def cancel(self):
        Document.objects.filter(id=self.document.id).update(status="2242")
        self.document.paragraph_set.filter(status__in=["2202", "2212"]).update(status="2242")

    def test_initialization_failure_marks_unfinished_work_and_preserves_completed_paragraphs(self):
        self.add_paragraph("2222")
        self.model.side_effect = RuntimeError("model unavailable")
        with self.assertRaisesRegex(RuntimeError, "model unavailable"):
            self.run_document()
        self.assert_status("2232", "2232", "2222")

    def test_initialization_failure_without_paragraphs_cannot_be_reported_as_success(self):
        self.paragraph.delete()
        self.model.side_effect = RuntimeError("model unavailable")
        with self.assertRaises(RuntimeError):
            self.run_document()
        self.document.refresh_from_db()
        self.assertEqual(self.document.status, "2232")

    def test_selection_failure_does_not_mark_unrelated_paragraphs(self):
        self.add_paragraph("2202")
        self.model.side_effect = RuntimeError("model unavailable")
        with self.assertRaises(RuntimeError):
            self.run_selected(self.paragraph)
        self.assert_status("2232", "2232", "2202")

    def test_empty_result_is_terminal_and_other_paragraphs_still_run(self):
        self.add_paragraph("2202")
        self.model.return_value.invoke.side_effect = [
            SimpleNamespace(content=""),
            SimpleNamespace(content="<question>Why?</question>"),
        ]
        self.run_document()
        self.assert_status("2232", "2232", "2222")
        self.assertEqual(self.document.problemparagraphmapping_set.count(), 1)

    def test_invalid_model_output_never_creates_empty_questions_or_reports_success(self):
        replies = ["No questions available", "<question></question>", "<question>  </question>"]
        self.add_paragraph("2202")
        self.add_paragraph("2202")
        self.model.return_value.invoke.side_effect = [SimpleNamespace(content=text) for text in replies]
        self.run_document()
        self.assert_status("2232", "2232", "2232", "2232")
        self.assertFalse(self.document.problemparagraphmapping_set.exists())

    def test_valid_questions_survive_explanatory_text_and_repeated_answers(self):
        self.model.return_value.invoke.return_value = SimpleNamespace(
            content="Notes\n1. <question>Why?</question>\n\n2. <question>How?</question>"
        )
        self.run_document()
        self.run_document()
        self.assert_status("2222", "2222")
        self.assertCountEqual(
            self.document.problemparagraphmapping_set.values_list("problem__content", flat=True), ["Why?", "How?"]
        )

    def test_pending_filter_does_not_skip_a_page_as_paragraphs_finish(self):
        for _ in range(12):
            self.add_paragraph("2202")
        self.add_paragraph("2222")
        self.run_document([State.PENDING.value])
        self.assertEqual(self.model.return_value.invoke.call_count, 13)
        self.assertEqual(self.document.problemparagraphmapping_set.count(), 13)
        self.assert_status("2222", *(["2222"] * 14))

    def test_save_failure_is_reflected_in_document_and_paragraph(self):
        with patch("knowledge.services.problem_service.Problem.save", side_effect=RuntimeError("write failed")):
            self.run_document()
        self.assert_status("2232", "2232")

    def test_cancelled_before_start_stays_cancelled_on_repeated_finalization(self):
        self.cancel()
        self.run_selected(self.paragraph)
        self.assert_status("2252", "2252")
        self.run_document()
        self.assert_status("2252", "2252")
        self.model.assert_not_called()

    def test_cancel_during_inference_stops_the_rest_of_the_page(self):
        other = self.add_paragraph("2202")

        def cancel_while_running(*args):
            self.cancel()
            return SimpleNamespace(content="<question>Ignored?</question>")

        self.model.return_value.invoke.side_effect = cancel_while_running
        self.run_selected(self.paragraph, other)
        self.model.return_value.invoke.assert_called_once()
        self.assert_status("2252", "2252", "2252")
        self.assertFalse(self.document.problemparagraphmapping_set.exists())

    def test_retry_uses_the_pending_state_after_selecting_failures(self):
        self.paragraph.status = "2232"
        self.paragraph.save(update_fields=["status"])
        self.add_paragraph("2222")
        payload = {
            "document_id_list": [self.document.id],
            "resource_type": self.document.resource_type,
            "prompt": "{data}",
            "model_id": "model",
            "model_params_setting": {},
            "state_list": [State.FAILURE.value],
        }
        with (
            patch(
                "knowledge.serializers.document.DocumentBatchGenerateRelatedSerializer.for_workspace",
                return_value=payload,
            ),
            patch.object(
                generate.generate_related_by_document_id,
                "delay",
                side_effect=generate.generate_related_by_document_id.run,
            ),
        ):
            DocumentSerializers.BatchGenerateRelated(
                data={"knowledge_id": str(self.knowledge.id), "workspace_id": self.knowledge.workspace_id}
            ).batch_generate_related(payload)
        self.model.return_value.invoke.assert_called_once()
        self.assert_status("2222", "2222", "2222")

    def test_knowledge_dispatch_distinguishes_failed_and_queued_documents(self):
        Document.objects.create(knowledge=self.knowledge, name="Other", char_length=1, status="2202")
        with patch.object(
            generate.generate_related_by_document_id, "delay", side_effect=[OSError(), AlreadyQueued(30)]
        ) as dispatch:
            with self.assertRaises(RuntimeError):
                generate.generate_related_by_knowledge_id.run(self.knowledge.id, "model", {}, "{data}")
        self.assertEqual(dispatch.call_count, 2)
        self.assertEqual(Document.objects.get(id=dispatch.call_args_list[0].args[0]).status, "2232")
        self.assertEqual(Document.objects.get(id=dispatch.call_args_list[1].args[0]).status, "2202")

    def test_batch_continues_after_duplicate_and_delivery_failure(self):
        docs = [
            self.document,
            Document.objects.create(knowledge=self.knowledge, name="Failed", char_length=1, status="2202"),
            Document.objects.create(knowledge=self.knowledge, name="Queued", char_length=1, status="2202"),
        ]
        untouched = Paragraph.objects.create(
            knowledge=self.knowledge, document=docs[1], content="unselected", status="22n2"
        )
        selected = Paragraph.objects.create(
            knowledge=self.knowledge, document=docs[1], content="selected", status="2232"
        )
        payload = {
            "document_id_list": [doc.id for doc in docs],
            "resource_type": self.document.resource_type,
            "prompt": "{data}",
            "model_id": "model",
            "model_params_setting": {},
            "state_list": [State.FAILURE.value],
        }
        with (
            patch(
                "knowledge.serializers.document.DocumentBatchGenerateRelatedSerializer.for_workspace",
                return_value=payload,
            ),
            patch.object(
                generate.generate_related_by_document_id, "delay", side_effect=[AlreadyQueued(30), OSError(), None]
            ) as enqueue,
            self.assertRaises(AppApiException),
        ):
            DocumentSerializers.BatchGenerateRelated(
                data={"knowledge_id": str(self.knowledge.id), "workspace_id": self.knowledge.workspace_id}
            ).batch_generate_related(payload)
        self.assertEqual(enqueue.call_count, 3)
        self.assertEqual([Document.objects.get(id=d.id).status for d in docs], ["2202", "2232", "2202"])
        selected.refresh_from_db()
        untouched.refresh_from_db()
        self.assertEqual(selected.status, "2232")
        self.assertEqual(untouched.status, "22n2")

    def test_partial_selection_does_not_report_success_with_another_pending_paragraph(self):
        self.add_paragraph("2202")
        self.run_selected(self.paragraph)
        self.assert_status("2202", "2222", "2202")

    def test_revoke_uses_only_the_requested_task_bit(self):
        for task, original, expected in (
            (TaskType.EMBEDDING, "2224", "2225"),
            (TaskType.GENERATE_PROBLEM, "2242", "2252"),
            (TaskType.SYNC, "2422", "2522"),
            (TaskType.TOKENIZE, "4222", "5222"),
        ):
            with self.subTest(task=task):
                Document.objects.filter(pk=self.document.pk).update(status=original)
                Paragraph.objects.filter(pk=self.paragraph.pk).update(status=original)
                ListenerManagement.post_update_document_status(self.document.id, task)
                self.paragraph.refresh_from_db()
                self.assertEqual(self.paragraph.status, expected)


class ConcurrentGenerationDispatchTests(TransactionTestCase):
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
                with patch.object(generate, "maxkb_logger"):
                    generate.fail_generation_dispatch(knowledge.id, document.id)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                Document.objects.filter(pk=document.id).update(status="2202")
                Paragraph.objects.filter(pk=paragraph.id).update(status="2202")
                future = pool.submit(fail_delivery)
                self.assertTrue(ready.wait(timeout=5))
                # Publishing can reach the worker while the request still holds the document lock.
                with self.assertRaises(TimeoutError):
                    future.result(timeout=0.2)
            future.result(timeout=5)
        document.refresh_from_db()
        paragraph.refresh_from_db()
        self.assertEqual((document.status, paragraph.status), ("2232", "2232"))
