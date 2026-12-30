from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django.db import connection, connections
from django.test import TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from knowledge.models import (
    ContentOrigin,
    Document,
    Knowledge,
    KnowledgeFolder,
    Paragraph,
    Problem,
    ProblemParagraphMapping,
)
from knowledge.services import incremental_sync
from knowledge.services.incremental_sync import IncrementalDocumentSync


class IncrementalSyncPerformanceTests(TestCase):
    def setUp(self):
        self.knowledge = Knowledge.objects.create(name="Knowledge", desc="")
        self.document = Document.objects.create(knowledge=self.knowledge, name="Guide", char_length=0)
        self.strategy = {"index": {"title_as_question": True}}
        self.sync = IncrementalDocumentSync(self.document, self.strategy)

    def paragraphs(self, *titles):
        return Paragraph.objects.bulk_create(
            [
                Paragraph(
                    knowledge=self.knowledge,
                    document=self.document,
                    origin=ContentOrigin.SYNCED,
                    position=position,
                    title=title,
                    content=f"body {position}",
                )
                for position, title in enumerate(titles, 1)
            ]
        )

    def mapping(self, paragraph, problem, **meta):
        return ProblemParagraphMapping.objects.create(
            knowledge=self.knowledge, document=self.document, paragraph=paragraph, problem=problem, meta=meta
        )

    def test_unchanged_titles_use_one_read_without_writes(self):
        paragraphs = self.paragraphs(*(f"Title {i}" for i in range(100)))
        with CaptureQueriesContext(connection) as initial:
            self.sync._sync_title_questions(paragraphs)
        self.assertLessEqual(len(initial), 6)
        with CaptureQueriesContext(connection) as repeated:
            self.sync._sync_title_questions(paragraphs)
        self.assertEqual(len(repeated), 1)
        self.assertTrue(repeated[0]["sql"].startswith("SELECT"))
        self.assertEqual(Problem.objects.filter(knowledge=self.knowledge).count(), 100)
        self.assertEqual(self.document.problemparagraphmapping_set.count(), 100)

    def test_duplicate_titles_reuse_one_problem_and_preserve_a_manual_mapping(self):
        first, second, third = self.paragraphs(" Same ", "Same", "Same")
        existing = Problem.objects.create(knowledge=self.knowledge, content="Same")
        manual = self.mapping(first, existing, owner="manual")
        self.sync._sync_title_questions([first, second, third])
        manual.refresh_from_db()
        self.assertEqual(manual.meta, {"owner": "manual"})
        self.assertEqual(existing.problemparagraphmapping_set.count(), 3)
        self.assertEqual(existing.problemparagraphmapping_set.filter(meta__index_source="paragraph_title").count(), 2)
        self.assertEqual(Problem.objects.filter(knowledge=self.knowledge).count(), 1)

    def test_historical_duplicate_problems_keep_existing_links_and_statistics(self):
        first, second = self.paragraphs("Same", "Same")
        duplicates = [Problem.objects.create(knowledge=self.knowledge, content="Same", hit_num=i) for i in (2, 7)]
        first_problem, linked_problem = sorted(duplicates, key=lambda problem: problem.id)
        self.mapping(first, linked_problem, owner="manual")
        self.sync._sync_title_questions([first, second])
        self.assertEqual(first.problemparagraphmapping_set.get().problem_id, linked_problem.id)
        self.assertEqual(second.problemparagraphmapping_set.get().problem_id, first_problem.id)
        self.assertCountEqual(
            Problem.objects.filter(knowledge=self.knowledge).values_list("hit_num", flat=True), [2, 7]
        )

    def test_changed_and_empty_titles_remove_only_stale_automatic_links(self):
        first, second, untouched = self.paragraphs("Old", "Old", "Other")
        self.sync._sync_title_questions([first, second, untouched])
        old = Problem.objects.get(knowledge=self.knowledge, content="Old")
        manual = self.mapping(untouched, old, owner="manual")
        first.title, second.title = "New", "  "
        self.sync._sync_title_questions([first, second])
        self.assertEqual(first.problemparagraphmapping_set.get().problem.content, "New")
        self.assertFalse(second.problemparagraphmapping_set.exists())
        self.assertTrue(Problem.objects.filter(pk=old.id).exists())
        self.assertTrue(ProblemParagraphMapping.objects.filter(pk=manual.id).exists())
        self.assertEqual(untouched.problemparagraphmapping_set.count(), 2)

    def test_swapping_titles_reuses_existing_problem_ids(self):
        first, second = self.paragraphs("A", "B")
        self.sync._sync_title_questions([first, second])
        first_problem = first.problemparagraphmapping_set.get().problem_id
        second_problem = second.problemparagraphmapping_set.get().problem_id
        first.title, second.title = "B", "A"
        self.sync._sync_title_questions([first, second])
        self.assertEqual(first.problemparagraphmapping_set.get().problem_id, second_problem)
        self.assertEqual(second.problemparagraphmapping_set.get().problem_id, first_problem)

    def test_disabling_titles_removes_orphans_but_keeps_shared_problems_and_manual_paragraphs(self):
        a, b, manual = self.paragraphs("A", "B", "C")
        manual.origin = ContentOrigin.MANUAL
        manual.save(update_fields=["origin"])
        self.sync._sync_title_questions([a, b, manual])
        problem = a.problemparagraphmapping_set.get().problem
        self.mapping(manual, problem)
        IncrementalDocumentSync(
            self.document, {"index": {"title_as_question": False}}, source_authoritative=True
        )._sync_title_questions([a, b])
        self.assertCountEqual(
            Problem.objects.filter(knowledge=self.knowledge).values_list("content", flat=True), ["A", "C"]
        )
        self.assertEqual(manual.problemparagraphmapping_set.count(), 2)
        self.assertEqual(self.document.problemparagraphmapping_set.count(), 2)

    def test_identical_snapshot_preserves_ids_and_skips_paragraph_and_question_writes(self):
        snapshot = [{"title": f"Title {i}", "content": f"Text {i}"} for i in range(20)]
        created = self.sync.merge(snapshot)
        with CaptureQueriesContext(connection) as queries:
            repeated = self.sync.merge(snapshot)
        self.assertEqual(repeated.unchanged_ids, created.created_ids)
        self.assertEqual(repeated.reembed_ids, [])
        writes = [q["sql"].split()[0:2] for q in queries if q["sql"].startswith(("UPDATE", "INSERT", "DELETE"))]
        self.assertEqual(writes, [["UPDATE", '"document"']])

    def test_unchanged_text_still_updates_source_metadata_and_rebuilds_changed_chunks(self):
        snapshot = [{"title": "Heading", "content": "word " * 100}]
        paragraph_id = self.sync.merge(snapshot).created_ids[0]
        before = Paragraph.objects.get(pk=paragraph_id)
        updated = timezone.now()
        snapshot[0]["source_updated_at"] = updated
        self.sync.merge(snapshot)
        self.assertEqual(Paragraph.objects.get(pk=paragraph_id).source_updated_at, updated)
        strategy = {**self.strategy, "split": {"child_length": 50}}
        result = IncrementalDocumentSync(self.document, strategy).merge(snapshot)
        after = Paragraph.objects.get(pk=paragraph_id)
        self.assertNotEqual(after.chunks, before.chunks)
        self.assertEqual(after.chunks, incremental_sync.text_to_chunk(after.content, 50))
        self.assertEqual(result.reembed_ids, [paragraph_id])

    def test_legacy_content_hashes_are_computed_once_per_candidate(self):
        paragraphs = self.paragraphs(*(f"Heading {i}" for i in range(40)))
        remote = [{"title": p.title, "content": p.content} for p in reversed(paragraphs)]
        with patch.object(incremental_sync, "paragraph_hash", wraps=incremental_sync.paragraph_hash) as digest:
            self.sync.merge(remote)
        # One pass over incoming content and one over unkeyed legacy paragraphs.
        self.assertLessEqual(digest.call_count, 2 * len(paragraphs))
        self.assertEqual(
            list(self.document.paragraph_set.order_by("position").values_list("id", flat=True)),
            [p.id for p in reversed(paragraphs)],
        )


class ConcurrentTitleSyncTests(TransactionTestCase):
    def test_concurrent_documents_reuse_problems_in_the_same_knowledge(self):
        KnowledgeFolder.objects.get_or_create(id="default", defaults={"name": "Root"})
        knowledge = Knowledge.objects.create(name="Knowledge", desc="")
        documents = [Document.objects.create(knowledge=knowledge, name=f"Doc {i}", char_length=0) for i in range(4)]
        snapshot = [{"title": f"Title {i}", "content": f"Body {i}"} for i in range(25)]
        ready = Barrier(len(documents))

        def sync(document):
            try:
                ready.wait(timeout=5)
                IncrementalDocumentSync(document, {"index": {"title_as_question": True}}).merge(snapshot)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(documents)) as pool:
            list(pool.map(sync, documents))

        problems = Problem.objects.filter(knowledge=knowledge)
        self.assertCountEqual(problems.values_list("content", flat=True), [item["title"] for item in snapshot])
        for document in documents:
            self.assertCountEqual(
                document.problemparagraphmapping_set.values_list("problem_id", flat=True),
                problems.values_list("id", flat=True),
            )
