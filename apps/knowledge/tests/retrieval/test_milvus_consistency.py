"""PG scope and transaction regressions for PR #7445 (real PostgreSQL required)."""

import json
import os
import time
from unittest import skipUnless
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.db import transaction
from django.test import TestCase, TransactionTestCase

from common.config.embedding_config import VectorStore
from common.event.listener_manage import ListenerManagement
from common.exception.app_exception import AppApiException
from knowledge.models import (
    AssetProcessStatus,
    Document,
    Embedding,
    File,
    Knowledge,
    KnowledgeFolder,
    LocalState,
    Paragraph,
    ParagraphAsset,
    SearchMode,
    SourceType,
)
from knowledge.services.paragraph_assets import embed_paragraph_assets
from knowledge.vector.milvus_vector import MilvusVector
from knowledge.vector.pg_vector import PGVector
from maxkb.const import CONFIG


class MilvusConsistencyTests(TestCase):
    def setUp(self):
        self.source = Knowledge.objects.create(name="Source", workspace_id="default")
        self.target = Knowledge.objects.create(name="Target", workspace_id="default")
        self.document = Document.objects.create(knowledge=self.source, name="Document", char_length=0)
        self.paragraph = Paragraph.objects.create(knowledge=self.source, document=self.document, content="text")
        self.row = self.create_embedding(self.paragraph)
        self.store = MilvusVector()
        self.enterContext(patch.object(MilvusVector, "_existing", set()))
        self.enterContext(patch.object(MilvusVector, "_loaded", set()))
        self.enterContext(patch("knowledge.vector.milvus_vector.maxkb_logger"))
        self.query = self.enterContext(patch.object(self.store, "_query_records"))
        self.query.return_value = [{"id": self.row.id, "embedding": [1.0, 0.0]}]
        self.upsert = self.enterContext(patch.object(self.store, "_upsert_records"))
        self.delete = self.enterContext(patch.object(self.store, "_delete_ids"))

    def create_embedding(self, paragraph, *, source_id=None, source_type=SourceType.PARAGRAPH, **values):
        return Embedding.objects.create(
            id=str(uuid4()),
            knowledge=paragraph.knowledge,
            document=paragraph.document,
            paragraph=paragraph,
            source_id=source_id or str(paragraph.id),
            source_type=source_type,
            **values,
        )

    def move(self):
        self.store.update_by_paragraph_id(str(self.paragraph.id), {"knowledge_id": str(self.target.id)})

    def assert_source_intact(self):
        self.row.refresh_from_db()
        self.assertEqual(self.row.knowledge_id, self.source.id)
        self.delete.assert_not_called()

    def test_rejected_image_write_rolls_back_pg_metadata(self):
        row = Embedding(
            id=str(uuid4()),
            knowledge=self.source,
            document=self.document,
            paragraph=self.paragraph,
            source_type=SourceType.IMAGE,
            source_id=str(uuid4()),
            meta={"unit_type": "image"},
            embedding=[0.1, 0.9],
        )
        self.upsert.side_effect = AppApiException(500, "write rejected")
        with self.assertRaises(AppApiException):
            self.store.save_embeddings([row])
        self.assertFalse(Embedding.objects.filter(id=row.id).exists())
        self.assertEqual(row.embedding, [0.1, 0.9])
        self.assert_source_intact()

    def test_image_removal_cleans_only_selected_vectors_after_commit(self):
        asset_id = str(uuid4())
        image = self.create_embedding(self.paragraph, source_type=SourceType.IMAGE, source_id=asset_id)
        other = Paragraph.objects.create(knowledge=self.source, document=self.document, content="other")
        retained = self.create_embedding(other, source_type=SourceType.IMAGE, source_id=asset_id)

        def remove():
            self.store.delete_by_source_ids([asset_id], SourceType.IMAGE, paragraph_id=self.paragraph.id)

        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError), transaction.atomic():
                remove()
                raise RuntimeError("edit cancelled")
        self.delete.assert_not_called()
        self.assertTrue(Embedding.objects.filter(id=image.id).exists())
        with self.captureOnCommitCallbacks(execute=True):
            remove()
            self.delete.assert_not_called()
        self.delete.assert_called_once_with(str(self.source.id), [image.id])
        self.assertCountEqual(Embedding.objects.values_list("id", flat=True), [self.row.id, retained.id])

    def test_pg_index_skips_milvus_metadata_without_vectors(self):
        PGVector().ensure_knowledge_index(str(self.source.id))

    def test_pg_search_keeps_historical_image_hit_alongside_milvus_metadata(self):
        image = self.create_embedding(
            self.paragraph, source_type=SourceType.IMAGE, source_id=str(uuid4()), embedding=[1.0, 0.0]
        )
        for mode in (SearchMode.embedding, SearchMode.blend):
            with self.subTest(mode=mode):
                hits = PGVector().query("chart", [1.0, 0.0], [str(self.source.id)], None, [], [], True, 1, 0.5, mode)
                self.assertEqual([hit["source_id"] for hit in hits], [image.source_id])

    def test_lookup_or_target_write_failure_preserves_pg_and_source(self):
        for failing_call in (self.query, self.upsert):
            with self.subTest(operation=failing_call):
                failing_call.side_effect = AppApiException(500, "injected failure")
                with self.captureOnCommitCallbacks(execute=True), self.assertRaises(AppApiException):
                    self.move()
                self.assert_source_intact()
                failing_call.side_effect = None

    def test_incomplete_lookup_aborts_milvus_only_move(self):
        self.query.return_value = []
        with self.captureOnCommitCallbacks(execute=True), self.assertRaises(AppApiException):
            self.move()
        self.assert_source_intact()
        self.upsert.assert_not_called()

    def test_pg_failure_after_copy_never_deletes_source(self):
        from django.db.models import QuerySet

        with patch.object(QuerySet, "update", side_effect=RuntimeError("PG update failed")):
            with self.captureOnCommitCallbacks(execute=True), self.assertRaises(RuntimeError):
                self.move()
        self.upsert.assert_called_once()
        self.assert_source_intact()

    def test_outer_transaction_rollback_never_deletes_source(self):
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError), transaction.atomic():
                self.move()
                raise RuntimeError("later document migration failure")
        self.assert_source_intact()

    def test_success_deletes_only_copied_ids_after_pg_commit(self):
        historical = self.create_embedding(self.paragraph, embedding="[0, 1]")
        with self.captureOnCommitCallbacks(execute=True):
            self.move()
            self.delete.assert_not_called()
            self.row.refresh_from_db()
            self.assertEqual(self.row.knowledge_id, self.target.id)
        self.delete.assert_called_once_with(str(self.source.id), [self.row.id])
        historical.refresh_from_db()
        self.assertEqual(historical.knowledge_id, self.target.id)
        self.assertIsNotNone(historical.embedding)

    def test_failed_cleanup_keeps_target_vector_and_pg_target_scope(self):
        self.delete.side_effect = AppApiException(500, "cleanup failed")
        with self.assertRaises(AppApiException), self.captureOnCommitCallbacks(execute=True):
            self.move()
        self.row.refresh_from_db()
        self.assertEqual(self.row.knowledge_id, self.target.id)
        self.assertEqual(self.upsert.call_args.args[0], str(self.target.id))

    def test_delayed_cleanup_preserves_vectors_moved_back_to_source(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.move()
            # Model a later committed move back before the first cleanup callback runs.
            Embedding.objects.filter(id=self.row.id).update(knowledge=self.source)
        self.assert_source_intact()

    def test_replacement_clears_historical_pg_vector_only_after_success(self):
        Embedding.objects.filter(id=self.row.id).update(embedding="[1, 0]")
        self.upsert.side_effect = AppApiException(500, "write failed")
        with self.assertRaises(AppApiException):
            self.store.update_by_source_id(self.row.source_id, {"embedding": [0.0, 1.0]})
        self.row.refresh_from_db()
        self.assertIsNotNone(self.row.embedding)
        self.upsert.side_effect = None
        self.store.update_by_source_id(self.row.source_id, {"embedding": [0.0, 1.0]})
        self.row.refresh_from_db()
        self.assertIsNone(self.row.embedding)
        self.assertEqual(self.upsert.call_args.args[1][0]["embedding"], [0.0, 1.0])

    def test_search_rechecks_scope_state_and_refills_rejected_candidates(self):
        rows = [self.create_embedding(self.paragraph) for _ in range(7)]
        Embedding.objects.filter(id=rows[0].id).update(knowledge=self.target)
        Embedding.objects.filter(id=rows[1].id).update(is_active=False)
        Embedding.objects.filter(id=rows[2].id).update(document_id=uuid4())
        Embedding.objects.filter(id=rows[3].id).update(paragraph_id=uuid4())
        for row, values in zip(
            rows[4:], [{"local_state": LocalState.DELETED}, {"is_active": False}, {"knowledge": self.target}]
        ):
            paragraph = Paragraph.objects.create(knowledge=self.source, document=self.document, content="stale")
            Paragraph.objects.filter(id=paragraph.id).update(**values)
            Embedding.objects.filter(id=row.id).update(paragraph=paragraph)
        hits = [{"id": f"orphan-{i}", "distance": 1.0} for i in range(12)]
        hits += [{"id": row.id, "distance": 0.99} for row in rows]
        hits += [{"id": self.row.id, "distance": 0.8}]

        def search(_path, body):
            excluded = json.loads(body["filter"].split("id not in ")[-1]) if " and id not in " in body["filter"] else []
            return True, {"code": 0, "data": [hit for hit in hits if hit["id"] not in excluded][: body["limit"]]}

        with (
            patch.object(self.store, "_has_collection", return_value=True),
            patch.object(self.store, "_post", side_effect=search) as post,
        ):
            result = self.store._milvus_search(
                str(self.source.id), [1.0, 0.0], 1, True, [str(self.document.id)], [], []
            )
        self.assertEqual([hit["id"] for hit in result], [self.row.id])
        self.assertGreater(post.call_count, 1)

    def test_search_rechecks_document_and_paragraph_exclusions(self):
        for documents, excluded_documents, excluded_paragraphs in (
            ([str(uuid4())], [], []),
            (None, [str(self.document.id)], []),
            (None, [], [str(self.paragraph.id)]),
        ):
            with self.subTest(scope=(documents, excluded_documents, excluded_paragraphs)):
                with (
                    patch.object(self.store, "_has_collection", return_value=True),
                    patch.object(
                        self.store,
                        "_post",
                        return_value=(True, {"code": 0, "data": [{"id": self.row.id, "distance": 1.0}]}),
                    ),
                ):
                    self.assertEqual(
                        self.store._milvus_search(
                            str(self.source.id), [1.0, 0.0], 1, True, documents, excluded_documents, excluded_paragraphs
                        ),
                        [],
                    )


@skipUnless(os.environ.get("MILVUS_LIVE_TEST_URL"), "Requires a dedicated disposable Milvus instance")
class MilvusLiveConsistencyTests(TransactionTestCase):
    """Real PostgreSQL + Milvus; only synthetic UUID collections are created and dropped."""

    def setUp(self):
        KnowledgeFolder.objects.get_or_create(id="default", defaults={"name": "Default"})
        self.enterContext(patch.dict(CONFIG, MILVUS_URI=os.environ["MILVUS_LIVE_TEST_URL"], MILVUS_TOKEN=""))
        self.enterContext(patch.object(MilvusVector, "_session", None))
        self.enterContext(patch.object(MilvusVector, "_uri", ""))
        self.enterContext(patch.object(MilvusVector, "_existing", set()))
        self.enterContext(patch.object(MilvusVector, "_loaded", set()))
        self.store = MilvusVector()
        self.source = Knowledge.objects.create(name="Live source", workspace_id="default")
        self.target = Knowledge.objects.create(name="Live target", workspace_id="default")
        self.document = Document.objects.create(knowledge=self.source, name="Document", char_length=0)
        self.paragraph = Paragraph.objects.create(knowledge=self.source, document=self.document, content="text")
        self.row = Embedding.objects.create(
            id=str(uuid4()),
            knowledge=self.source,
            document=self.document,
            paragraph=self.paragraph,
            source_id=str(self.paragraph.id),
            source_type=SourceType.PARAGRAPH,
        )
        self.record = {
            "id": self.row.id,
            "embedding": [1.0, 0.0],
            "document_id": str(self.document.id),
            "paragraph_id": str(self.paragraph.id),
            "source_id": self.row.source_id,
            "source_type": int(self.row.source_type),
            "is_active": True,
        }
        self.addCleanup(self.cleanup_collections)
        self.store._upsert_records(str(self.source.id), [self.record])

    def cleanup_collections(self):
        try:
            for knowledge in (self.source, self.target):
                self.store.drop_knowledge_index(str(knowledge.id))
        finally:
            if MilvusVector._session is not None:
                MilvusVector._session.close()

    def create_image(self, paragraph):
        file = File(file_name="chart.png")
        File.objects.bulk_create([file])
        return ParagraphAsset.objects.create(
            knowledge=paragraph.knowledge,
            document=paragraph.document,
            paragraph=paragraph,
            file=file,
            position=1,
            caption="chart",
            ocr_text="revenue",
            description="growth",
            process_status=AssetProcessStatus.SUCCESS,
        )

    def test_reembedding_replaces_pg_images_and_milvus_body_in_the_same_collection(self):
        asset = self.create_image(self.paragraph)
        model = MagicMock()
        model.supports_image_embedding.return_value = True
        model.embed_documents.side_effect = lambda texts: [[0.0, 1.0] for _ in texts]
        model.embed_images.return_value = [[1.0, 0.0]]
        with patch.object(File, "get_bytes", return_value=b"image"):
            with patch.object(VectorStore, "instance", PGVector()):
                self.assertEqual(embed_paragraph_assets([self.paragraph.id], model), 3)
            with patch.object(VectorStore, "instance", self.store):
                ListenerManagement.embedding_by_paragraph(str(self.paragraph.id), model)

        rows = Embedding.objects.filter(paragraph=self.paragraph)
        self.assertFalse(rows.filter(embedding__isnull=False).exists())
        self.assertEqual(rows.filter(source_id=asset.id, source_type=SourceType.IMAGE).count(), 3)
        self.assertTrue(rows.filter(source_type=SourceType.PARAGRAPH).exists())
        ids = list(rows.values_list("id", flat=True))
        records = self.store._query_records(str(self.source.id), [self.row.id, *ids], ["source_id"])
        self.assertCountEqual([r["id"] for r in records], ids)

    def test_new_image_units_and_legacy_pg_images_are_recalled_together(self):
        document = Document.objects.create(knowledge=self.target, name="Images", char_length=0)
        old = self.create_image(Paragraph.objects.create(knowledge=self.target, document=document, content="old"))
        new = self.create_image(Paragraph.objects.create(knowledge=self.target, document=document, content="new"))
        model = MagicMock()
        model.supports_image_embedding.return_value = True
        model.embed_documents.return_value = [[0.0, 1.0], [-1.0, 0.0]]
        model.embed_images.side_effect = [[[0.8, 0.6]], [[1.0, 0.0]]]
        with patch.object(File, "get_bytes", return_value=b"image"):
            with patch.dict(CONFIG, VECTOR_STORE_NAME="", MILVUS_URI=""), patch.object(VectorStore, "instance", None):
                self.assertEqual(embed_paragraph_assets([old.paragraph_id], model), 3)
            self.assertEqual(Embedding.objects.filter(source_id=old.id, embedding__isnull=False).count(), 3)
            with patch.dict(CONFIG, VECTOR_STORE_NAME=""), patch.object(VectorStore, "instance", None):
                self.assertEqual(embed_paragraph_assets([new.paragraph_id], model), 3)

        kid = str(self.target.id)
        rows = list(Embedding.objects.filter(source_id=new.id))
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row.embedding is None for row in rows))
        ids = [row.id for row in rows]
        vectors = self.store._query_records(kid, ids, ["embedding", "source_type", "source_id"])
        self.assertCountEqual([v["id"] for v in vectors], ids)
        self.assertTrue(all(v["source_type"] == SourceType.IMAGE and v["source_id"] == str(new.id) for v in vectors))
        self.assertCountEqual([v["embedding"] for v in vectors], [[0, 1], [-1, 0], [1, 0]])

        def search(mode):
            return self.store.query("revenue", [1.0, 0.0], [kid], None, [], [], True, 3, 0.0, mode)

        for _ in range(20):
            if len(search(SearchMode.embedding)) == 2:
                break
            time.sleep(0.2)
        for mode in (SearchMode.embedding, SearchMode.blend):
            hits = search(mode)
            self.assertEqual([hit["source_id"] for hit in hits], [str(new.id), str(old.id)])
            self.assertTrue(all(hit["meta"]["unit_type"] == "image" for hit in hits))
        hits = search(SearchMode.keywords)
        self.assertCountEqual([hit["source_id"] for hit in hits], [str(new.id), str(old.id)])
        self.assertTrue(all(hit["meta"]["content_type"] == "image_description" for hit in hits))
        self.store.delete_by_source_ids([str(new.id)], SourceType.IMAGE, paragraph_id=new.paragraph_id)
        self.assertFalse(Embedding.objects.filter(id__in=ids).exists())
        self.assertEqual(self.store._query_records(kid, ids, ["embedding"]), [])
        self.assertEqual([hit["source_id"] for hit in search(SearchMode.embedding)], [str(old.id)])

    def test_move_copies_before_cleanup_and_stale_source_is_not_recalled(self):
        with transaction.atomic():
            Document.objects.filter(id=self.document.id).update(knowledge=self.target)
            Paragraph.objects.filter(id=self.paragraph.id).update(knowledge=self.target)
            self.store.update_by_paragraph_id(str(self.paragraph.id), {"knowledge_id": str(self.target.id)})
            for knowledge in (self.source, self.target):
                rows = self.store._query_records(str(knowledge.id), [self.row.id], ["embedding"])
                self.assertEqual(rows[0]["embedding"], [1.0, 0.0])
        self.assertEqual(self.store._query_records(str(self.source.id), [self.row.id], ["embedding"]), [])
        # Reintroduce the stale source copy that a failed cleanup could leave behind.
        self.store._upsert_records(str(self.source.id), [self.record])
        self.assertEqual(len(self.store._query_records(str(self.source.id), [self.row.id], ["embedding"])), 1)
        self.assertEqual(self.store._milvus_search(str(self.source.id), [1.0, 0.0], 1, True, None, [], []), [])
        result = []
        for _ in range(20):
            result = self.store._milvus_search(str(self.target.id), [1.0, 0.0], 1, True, None, [], [])
            if result:
                break
            time.sleep(0.2)
        self.assertEqual([row["id"] for row in result], [self.row.id])

    def test_outer_rollback_retains_source_and_retry_after_other_worker_drop(self):
        with self.assertRaises(RuntimeError), transaction.atomic():
            self.store.update_by_paragraph_id(str(self.paragraph.id), {"knowledge_id": str(self.target.id)})
            raise RuntimeError("rollback")
        self.row.refresh_from_db()
        self.assertEqual(self.row.knowledge_id, self.source.id)
        self.assertEqual(len(self.store._query_records(str(self.source.id), [self.row.id], ["embedding"])), 1)
        self.store._post_required(
            "/v2/vectordb/collections/drop", {"collectionName": self.store._collection_name(str(self.source.id))}
        )
        with self.assertRaises(AppApiException):
            self.store._upsert_records(str(self.source.id), [self.record])
        self.store._upsert_records(str(self.source.id), [self.record])
        self.assertEqual(len(self.store._query_records(str(self.source.id), [self.row.id], ["embedding"])), 1)
