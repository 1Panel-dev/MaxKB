"""Image ZIPs round-trip through the export, preview and batch import endpoints."""

import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from common.auth.struct.auth import Auth
from common.exception.app_exception import AppApiException
from django.core import signing
from django.test import TestCase
from django.urls import resolve
from PIL import Image
from rest_framework.test import APIRequestFactory, force_authenticate

from knowledge.models import (
    AssetProcessStatus,
    Document,
    DocumentResourceType,
    File,
    FileSourceType,
    Knowledge,
    KnowledgeType,
    LocalState,
    Paragraph,
    ParagraphAsset,
)
from knowledge.serializers.image_document import ImageDocumentSerializers
from knowledge.services.document_strategy import document_source_hash
from knowledge.services.image_documents import ImageDocumentService


class ImageArchiveTests(TestCase):
    def setUp(self):
        self.user_id = str(uuid4())
        self.source = Knowledge.objects.create(name="图库", type=KnowledgeType.BASE)
        self.target = Knowledge.objects.create(name="Target", type=KnowledgeType.WORKFLOW, file_count_limit=1)
        self.service = ImageDocumentService("default", self.target.id, self.user_id)
        self.enterContext(patch("knowledge.models.knowledge.is_seaweedfs_enabled", return_value=True))
        self.enterContext(patch("knowledge.models.knowledge.get_bucket", return_value="test"))
        self.enterContext(patch("knowledge.services.image_documents.get_bucket", return_value="test"))
        client = self.enterContext(patch("knowledge.models.knowledge.get_s3_client")).return_value
        self.enterContext(patch("knowledge.services.file_cleanup.get_s3_client", return_value=client))
        self.storage = {}
        client.put_object.side_effect = lambda Key, Body, **kwargs: self.storage.update({Key: Body})
        client.get_object.side_effect = lambda Key, **kwargs: {"Body": BytesIO(self.storage[Key])}
        client.delete_object.side_effect = lambda Key, **kwargs: self.storage.pop(Key)
        self.enterContext(patch("knowledge.serializers.image_document.DocumentSerializers.Operate.refresh"))
        self.enterContext(patch("common.log.log.Log.save"))

    def request(self, method, knowledge, suffix, data=None):
        path = f"/workspace/default/knowledge/{knowledge.id}/{suffix}"
        request = getattr(APIRequestFactory(), method)(path, data, format="json")
        force_authenticate(
            request,
            user=SimpleNamespace(id=self.user_id, type="TEST"),
            token=Auth(roles={"WORKSPACE_MANAGE:w:default"}, permissions={}),
        )
        match = resolve(path, urlconf="knowledge.urls")
        response = match.func(request, **match.kwargs)
        if response.streaming:
            self.assertEqual(response["Content-Type"], "application/zip")
            with response.file_to_stream:
                return b"".join(response.streaming_content)
        result = json.loads(response.content)
        self.assertEqual(result["code"], 200, result)
        return result["data"]

    def upload(self, content, name="images.ZIP"):
        file = File(file_name=name, meta={"user_id": self.user_id})
        file.save(content)
        return str(file.id)

    def add_image(self, color, title, content):
        buffer = BytesIO()
        Image.new("RGB", (2, 2), color).save(buffer, format="PNG")
        data = buffer.getvalue()
        service = ImageDocumentService("default", self.source.id, self.user_id)
        document_id = service.import_previews([self.upload(data, "同名.png")])[0]
        Document.objects.filter(id=document_id).update(name="改名")
        Paragraph.objects.filter(document_id=document_id).update(title=title, content=content)
        return data

    def upload_archive(self, *colors):
        buffer = BytesIO()
        images = []
        with ZipFile(buffer, "w") as archive:
            for index, color in enumerate(colors, 1):
                path = f"images/{index:06d}.png"
                data = BytesIO()
                Image.new("RGB", (2, 2), color).save(data, format="PNG")
                archive.writestr(path, data.getvalue())
                images.append(
                    {"path": path, "file_name": "same.png", "name": color, "title": "Original", "content": color}
                )
            archive.writestr("manifest.json", json.dumps({"version": 1, "images": images}))
        return self.upload(buffer.getvalue())

    def test_multiple_paragraphs_keep_order_original_image_and_draft_edits(self):
        self.add_image("blue", "Original", "Description")
        original = Paragraph.objects.get(knowledge=self.source)
        original.position = 2
        original.save()
        for position, title in [(3, "After"), (1, "Before"), (4, "Deleted")]:
            Paragraph.objects.create(
                document=original.document,
                knowledge=self.source,
                position=position,
                title=title,
                content=f"  {title}\n",
                local_state=LocalState.DELETED if position == 4 else LocalState.CLEAN,
            )
        ParagraphAsset.objects.create(
            knowledge=self.source,
            document=original.document,
            paragraph=original.document.paragraph_set.get(position=1),
            file_id=original.assets.get().file_id,
            source_asset_key="inline",
        )
        data = self.request("get", self.source, "export_image_zip")
        previews = self.request("post", self.target, "document/image/preview", {"file_id_list": [self.upload(data)]})
        expected = [
            {"title": "Before", "content": "  Before\n"},
            {"title": "Original", "content": "Description"},
            {"title": "After", "content": "  After\n"},
        ]
        self.assertEqual(previews[0]["content"], expected)
        file_id = previews[0]["source_file_id"]
        with self.assertRaises(AppApiException):
            self.service.import_previews([file_id], preview_list=[{**previews[0], "content": expected[:1]}])
        updated = self.request("put", self.target, f"document/image/preview/{file_id}", {"description": "Updated"})
        expected[1]["content"] = "Updated"
        self.assertEqual(updated["content"], expected)
        expected[2]["title"] = "Edited"
        previews[0]["content"] = [dict(p) for p in expected]
        previews[0]["content"][2]["problem_list"] = [{"content": "Follow-up question"}]
        self.request(
            "put", self.target, "document/image/batch_create", {"file_id_list": [file_id], "preview_list": previews}
        )
        document = Document.objects.get(knowledge=self.target)
        paragraphs = document.paragraph_set.order_by("position")
        self.assertEqual(list(paragraphs.values("title", "content")), expected)
        self.assertEqual(document.char_length, sum(len(p["content"]) for p in expected))
        self.assertEqual(document.source_hash, document_source_hash(expected))
        self.assertEqual(document.assets.get().paragraph_id, paragraphs[1].id)
        self.assertEqual(paragraphs[2].problemparagraphmapping_set.get().problem.content, "Follow-up question")
        self.assertEqual(paragraphs[1].content_schema[0]["file_id"], file_id)
        self.assertFalse(paragraphs[0].content_schema)
        exported = self.request("get", self.target, "export_image_zip")
        self.assertEqual(self.service.generate_previews_by_file_ids([self.upload(exported)])[0]["content"], expected)

    def test_legacy_zip_edits_survive_preview_reload_and_ids_only_import_over_file_limit(self):
        previews = self.service.generate_previews_by_file_ids([self.upload_archive("red", "blue")])
        ids = [item["source_file_id"] for item in previews]
        path = f"document/image/preview/{ids[0]}"
        renamed = self.request("put", self.target, path, {"name": "renamed.png"})
        self.assertEqual(renamed["name"], "renamed.png")
        self.assertEqual(renamed["content"], previews[0]["content"])
        self.request("put", self.target, path, {"description": "Edited text"})
        current = self.request("get", self.target, path)
        self.assertEqual(current["content"], [{"title": "Original", "content": "Edited text"}])
        self.request("put", self.target, "document/image/batch_create", {"file_id_list": ids})
        doc = Document.objects.get(knowledge=self.target, name="renamed.png")
        self.assertEqual(doc.paragraph_set.get().content, "Edited text")
        self.assertEqual(doc.assets.get().description, "Edited text")
        self.assertEqual(Document.objects.get(knowledge=self.target, name="blue").paragraph_set.get().content, "blue")

    def test_all_archives_are_validated_before_saving_images(self):
        self.target.file_count_limit = 2
        self.target.save()
        first = self.upload_archive("red")
        for second in (self.upload(b"invalid"), self.upload_archive("blue", "green")):
            with self.subTest(second=second), patch("knowledge.services.image_documents.MAX_ARCHIVE_IMAGES", 2):
                with patch.object(File, "save") as save, self.assertRaises(AppApiException):
                    self.service.generate_previews_by_file_ids([first, second])
                save.assert_not_called()

    def test_mixed_zip_batches_keep_their_bytes_and_enforce_the_expanded_limit(self):
        self.target.file_count_limit = 5
        self.target.save()
        loose = self.add_image("green", "Loose", "")
        sources = [self.upload_archive("red", "blue"), self.upload(loose, "green.png"), self.upload_archive("yellow")]
        with patch("knowledge.services.image_documents.MAX_ARCHIVE_IMAGES", 3), self.assertRaises(AppApiException):
            self.service.generate_previews_by_file_ids(sources)
        with patch("knowledge.services.image_documents.MAX_ARCHIVE_IMAGES", 4):
            previews = self.service.generate_previews_by_file_ids(sources)
        ids = [item["source_file_id"] for item in previews]
        self.assertEqual([item["name"] for item in previews], ["red", "blue", "green.png", "yellow"])
        with patch("knowledge.services.image_documents.MAX_ARCHIVE_IMAGES", 3), self.assertRaises(AppApiException):
            self.service.import_previews(ids, preview_list=previews)
        for file_id, color in zip(ids, ("red", "blue", "green", "yellow"), strict=True):
            with Image.open(BytesIO(File.objects.get(id=file_id).get_bytes())) as image:
                self.assertEqual(image.getpixel((0, 0)), Image.new("RGB", (1, 1), color).getpixel((0, 0)))

    def test_archive_text_edits_preserve_empty_values_and_reject_oversize_combined_text(self):
        preview = self.service.generate_previews_by_file_ids([self.upload_archive("red")])[0]
        file_id = preview["source_file_id"]
        self.service.update_preview(file_id, {"description": ""})
        with self.assertRaises(AppApiException):
            self.service.update_preview(file_id, {"description": "x" * 102400, "ocr_text": "extra"})
        self.assertEqual(self.service.get_preview(file_id)["content"], [{"title": "Original", "content": ""}])
        self.service.import_previews([file_id])
        self.assertEqual(Paragraph.objects.get(knowledge=self.target).content, "")

    def test_failed_preview_cleans_new_objects_and_retains_deduplicated_images(self):
        self.add_image("red", "shared", "shared")
        source_id = self.upload_archive("red", "blue")
        original_objects = self.storage.copy()
        original_count = File.objects.count()
        save = File.save

        def fail_after_upload(file, data):
            save(file, data)
            if len(self.storage) > len(original_objects):
                raise RuntimeError("failed after writing image")

        with patch.object(File, "save", fail_after_upload), self.assertRaises(RuntimeError):
            self.service.generate_previews_by_file_ids([source_id])
        self.assertEqual(self.storage, original_objects)
        self.assertEqual(File.objects.count(), original_count)

    def test_ids_only_import_groups_verified_archives_but_enforces_total_limit(self):
        previews = self.service.generate_previews_by_file_ids([self.upload_archive("red", "green")])
        ids = [item["source_file_id"] for item in previews]
        other = self.service.generate_previews_by_file_ids([self.upload_archive("blue")])[0]
        with self.assertRaises(AppApiException):
            self.service.import_previews([ids[0], other["source_file_id"]])
        with patch("knowledge.services.image_documents.MAX_ARCHIVE_IMAGES", 1), self.assertRaises(AppApiException):
            self.service.import_previews(ids)
        self.assertFalse(Document.objects.filter(knowledge=self.target).exists())
        self.assertEqual(len(self.service.import_previews(ids)), 2)

    def test_reject_invalid_signed_preview_metadata_and_extra_drafts(self):
        self.add_image("red", "Original", "Body")
        data = self.request("get", self.source, "export_image_zip")
        preview = self.service.generate_previews_by_file_ids([self.upload(data)])[0]
        file_id = preview["source_file_id"]
        with self.assertRaises(AppApiException):
            self.service.import_previews([file_id], preview_list=[{**preview, "content": preview["content"] * 2}])
        file = File.objects.get(id=file_id)
        salt = f"knowledge.image_archive.{file_id}"
        for invalid in ({"batch_id": "invalid"}, signing.dumps({"name": "bad", "batch_id": str(uuid4())}, salt=salt)):
            file.meta["image_preview"]["archive_entry"] = invalid
            File.objects.filter(id=file_id).update(meta=file.meta)
            with self.assertRaises(AppApiException):
                self.service.import_previews([file_id])
        self.assertFalse(Document.objects.filter(knowledge=self.target).exists())

    def test_export_preview_edit_and_import_more_images_than_the_file_limit(self):
        first = self.add_image("red", "标题", "  保留缩进\n第二行\n")
        second = self.add_image("blue", "", "")
        Document.objects.create(knowledge=self.source, name="ordinary", char_length=0)
        data = self.request("get", self.source, "export_image_zip")
        with ZipFile(BytesIO(data)) as archive:
            self.assertCountEqual(archive.namelist(), ["manifest.json", "images/000001.png", "images/000002.png"])
            self.assertEqual(archive.read("images/000001.png"), first)
            self.assertEqual(archive.read("images/000002.png"), second)
        zip_id = self.upload(data)
        with patch.object(ImageDocumentService, "_run_visual_processor") as recognize:
            previews = self.request(
                "post",
                self.target,
                "document/image/preview",
                {"file_id_list": [zip_id], "doc_strategy": {"visual": {"enabled": True, "model_id": str(uuid4())}}},
            )
            recognize.assert_not_called()
        self.assertEqual([item["name"] for item in previews], ["改名", "改名"])
        self.assertEqual(previews[0]["content"], [{"title": "标题", "content": "  保留缩进\n第二行\n"}])
        self.assertEqual(previews[1]["content"], [{"title": "", "content": ""}])
        file_ids = [item["source_file_id"] for item in previews]
        self.assertNotIn(zip_id, file_ids)
        self.assertEqual(
            File.objects.filter(id__in=file_ids, source_type=FileSourceType.TEMPORARY_120_MINUTE).count(), 2
        )
        self.assertFalse(Document.objects.filter(knowledge=self.target).exists())
        previews[1]["content"] = [{"title": "新标题", "content": "编辑后的正文"}]
        payload = {"file_id_list": file_ids, "preview_list": previews}
        self.request("put", self.target, "document/image/batch_create", payload)
        for preview, original in zip(previews, [first, second]):
            file = File.objects.get(id=preview["source_file_id"])
            self.assertEqual(file.get_bytes(), original)
            self.assertEqual(file.file_name, "同名.png")
            self.assertEqual(file.source_type, FileSourceType.DOCUMENT)
            self.assertNotIn("archive_entry", file.meta["image_preview"])
            document = Document.objects.get(id=file.source_id, knowledge=self.target)
            self.assertEqual(document.name, "改名")
            self.assertEqual(document.resource_type, DocumentResourceType.IMAGE)
            paragraph = Paragraph.objects.get(document=document)
            self.assertEqual(paragraph.local_state, LocalState.MODIFIED)
            self.assertEqual(paragraph.title, preview["content"][0]["title"])
            self.assertEqual(paragraph.content, preview["content"][0]["content"])
            asset = ParagraphAsset.objects.get(paragraph=paragraph)
            self.assertEqual(asset.file_id, file.id)
            self.assertEqual(asset.process_status, AssetProcessStatus.SKIPPED)
        with self.assertRaises(AppApiException):
            self.service.import_previews(file_ids, preview_list=previews)
        with ZipFile(BytesIO(self.request("get", self.target, "export_image_zip"))) as archive:
            self.assertEqual(len(archive.namelist()), 3)

    def test_mixed_upload_recognizes_only_loose_images_and_keeps_the_upload_order(self):
        original = self.add_image("green", "Archived", "Original text")
        data = self.request("get", self.source, "export_image_zip")
        self.target.file_count_limit = 2
        self.target.save()
        image_id = self.upload(original, "loose.png")
        zip_id = self.upload(data)
        strategy = {"visual": {"enabled": True, "model_id": str(uuid4())}}
        with patch("knowledge.services.image_documents.resolve_visual_processor") as resolve_processor:
            resolve_processor.return_value.return_value = {"description": "Recognized"}
            previews = self.service.generate_previews_by_file_ids([zip_id, image_id], strategy)
        resolve_processor.return_value.assert_called_once()
        self.assertEqual(previews[0]["content"], [{"title": "Archived", "content": "Original text"}])
        self.assertEqual(previews[1]["content"], [{"title": "loose", "content": "Recognized"}])
        self.assertEqual(previews[1]["source_file_id"], image_id)
        ids = [preview["source_file_id"] for preview in previews]
        self.target.file_count_limit = 1
        self.target.save()
        with self.assertRaises(AppApiException):
            self.service.import_previews(ids, preview_list=previews)
        self.assertFalse(Document.objects.filter(knowledge=self.target).exists())

    def test_count_limit_cannot_be_bypassed_by_copying_an_archive_entry(self):
        self.add_image("red", "Caption", "Body")
        self.add_image("green", "Other", "Text")
        zip_id = self.upload(self.request("get", self.source, "export_image_zip"))
        previews = self.service.generate_previews_by_file_ids([zip_id])
        ids = [preview["source_file_id"] for preview in previews]
        File.objects.filter(id=ids[1]).update(meta=File.objects.get(id=ids[0]).meta)
        with self.assertRaises(AppApiException):
            self.service.import_previews(ids, preview_list=previews)
        self.assertFalse(Document.objects.filter(knowledge=self.target).exists())

    def test_invalid_zip_entries_and_images_are_rejected_before_storage(self):
        original = self.add_image("red", "Caption", "Body")
        data = self.request("get", self.source, "export_image_zip")
        with ZipFile(BytesIO(data)) as archive:
            entry = json.loads(archive.read("manifest.json"))["images"][0]
        self.target.file_size_limit = 1
        self.target.save()
        for path, content, changes in [
            ("../image.png", original, {}),
            ("images/000002.png", b"invalid", {}),
            ("images/000002.png", original, {"paragraphs": [{"title": "a" * 257, "content": ""}]}),
            ("images/000002.png", original, {"paragraphs": []}),
            ("images/000002.png", original, {"image_index": 1}),
            ("images/000002.png", original, {"file_name": "../test.png"}),
            ("images/000002.png", original + bytes(1024 * 1024), {}),
        ]:
            with self.subTest(path=path, changes=changes):
                buffer = BytesIO()
                with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
                    archive.writestr(entry["path"], original)
                    archive.writestr(path, content)
                    images = [entry, {**entry, "path": path, **changes}]
                    archive.writestr("manifest.json", json.dumps({"version": 2, "images": images}))
                file_id = self.upload(buffer.getvalue())
                with patch.object(File, "save") as save, self.assertRaises(AppApiException):
                    self.service.generate_previews_by_file_ids([file_id])
                save.assert_not_called()
        with self.assertRaises(AppApiException):
            self.service.generate_previews_by_file_ids([self.upload(b"not a zip")])

    def test_only_authorized_images_and_previews_are_accepted(self):
        serializer = ImageDocumentSerializers.Preview(
            data={"knowledge_id": self.source.id, "workspace_id": "default", "user_id": self.user_id}
        )
        with self.assertRaises(AppApiException):
            serializer.export_image_zip()
        self.add_image("red", "Caption", "Body")
        data = self.request("get", self.source, "export_image_zip")
        zip_id = self.upload(data)
        other_user = ImageDocumentService("default", self.target.id, uuid4())
        with self.assertRaises(AppApiException):
            other_user.generate_previews_by_file_ids([zip_id])
        preview = self.service.generate_previews_by_file_ids([zip_id])[0]
        with self.assertRaises(AppApiException):
            other_user.import_previews([preview["source_file_id"]])
        File.objects.filter(source_type=FileSourceType.DOCUMENT).update(source_id=str(uuid4()))
        with patch.object(File, "get_bytes") as read, self.assertRaises(AppApiException):
            serializer.export_image_zip()
        read.assert_not_called()

    def test_workspace_membership_alone_does_not_grant_export(self):
        path = f"/workspace/default/knowledge/{self.source.id}/export_image_zip"
        request = APIRequestFactory().get(path)
        force_authenticate(
            request,
            user=SimpleNamespace(id=self.user_id, type="TEST"),
            token=Auth(roles={"USER:w:default"}, permissions={}),
        )
        match = resolve(path, urlconf="knowledge.urls")
        with patch.object(ImageDocumentSerializers.Preview, "export_image_zip") as export:
            response = match.func(request, **match.kwargs)
        export.assert_not_called()
        self.assertEqual(json.loads(response.content)["code"], 403)
