from io import BytesIO
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from django.test import TestCase
from openpyxl import load_workbook

from common.exception.app_exception import AppApiException
from knowledge.models import (
    Document,
    DocumentResourceType,
    File,
    FileSourceType,
    Knowledge,
    Paragraph,
    Problem,
    ProblemParagraphMapping,
)
from knowledge.serializers.document import DocumentSerializers
from knowledge.serializers.knowledge import KnowledgeSerializer


class KnowledgeDocumentExportTests(TestCase):
    def setUp(self):
        self.knowledge = Knowledge.objects.create(name="Manuals", workspace_id="default")
        self.export = KnowledgeSerializer.Operate(
            data={"workspace_id": "default", "knowledge_id": str(self.knowledge.id), "user_id": str(uuid4())}
        )
        self.read_bytes = self.enterContext(patch.object(File, "get_bytes", autospec=True, return_value=b"image data"))
        self.create_document("Photo", DocumentResourceType.IMAGE)

    def create_document(self, name, resource_type):
        document = Document.objects.create(
            knowledge=self.knowledge, name=name, resource_type=resource_type, char_length=0
        )
        image = File(file_name=f"{name}.png", source_type=FileSourceType.DOCUMENT, source_id=str(document.id))
        File.objects.bulk_create([image])
        paragraph = Paragraph.objects.create(
            knowledge=self.knowledge, document=document, title=name, content=f"![{name}](./oss/file/{image.id})"
        )
        question = Problem.objects.create(knowledge=self.knowledge, content=f"What is {name}?")
        ProblemParagraphMapping.objects.create(
            knowledge=self.knowledge, document=document, paragraph=paragraph, problem=question
        )
        return (name, paragraph.content, question.content), f"oss/file/{image.id}"

    def assert_exports(self, sheet_name, expected_rows, expected_images):
        for export, content_type in (
            (self.export.export_excel, "application/vnd.ms-excel"),
            (self.export.export_zip, "application/zip"),
        ):
            with self.subTest(export=export.__name__):
                response = export()
                self.assertEqual(response["Content-Type"], content_type)
                content = response.content
                if content_type == "application/zip":
                    with ZipFile(BytesIO(content)) as archive:
                        self.assertCountEqual(archive.namelist(), ["knowledge.xlsx", *expected_images])
                        content = archive.read("knowledge.xlsx")
                workbook = load_workbook(BytesIO(content))
                self.addCleanup(workbook.close)
                self.assertEqual(workbook.sheetnames, [sheet_name])
                self.assertEqual(list(workbook.active.values)[1:], expected_rows)

    def test_mixed_knowledge_exports_regular_document_with_its_inline_image_and_question(self):
        row, image_path = self.create_document("Guide", DocumentResourceType.DOCUMENT)
        self.assert_exports("Guide", [row], [image_path])

    def test_image_only_knowledge_exports_an_empty_workbook(self):
        self.assert_exports("Sheet", [], [])

    def test_zip_exports_only_read_attachments_owned_by_the_requested_knowledge(self):
        def attachments(knowledge):
            document = Document.objects.create(knowledge=knowledge, name="Guide", char_length=0)
            paragraph = Paragraph.objects.create(knowledge=knowledge, document=document, content="text")
            files = [
                File(file_name="image.png", source_type=source_type, source_id=str(owner.id))
                for source_type, owner in (
                    (FileSourceType.KNOWLEDGE, knowledge),
                    (FileSourceType.DOCUMENT, document),
                    (FileSourceType.PARAGRAPH, paragraph),
                )
            ]
            File.objects.bulk_create(files)
            return paragraph, files

        paragraph, owned = attachments(self.knowledge)
        _, foreign = attachments(Knowledge.objects.create(name="Other"))
        paragraph.content = "\n".join(f"![image](./oss/file/{file.id})" for file in owned + foreign)
        paragraph.content += f'\n[link](./oss/file/{foreign[0].id})\n<video src="./oss/file/{foreign[1].id}">'
        paragraph.save(update_fields=["content"])
        scope = {"workspace_id": "default", "knowledge_id": str(self.knowledge.id)}
        document_id = str(paragraph.document_id)
        document = DocumentSerializers.Operate(data={**scope, "document_id": document_id})
        batch = DocumentSerializers.Batch(data=scope)
        for export in (
            self.export.export_zip,
            document.export_zip,
            lambda: batch.batch_export_zip({"id_list": [document_id]}),
        ):
            with self.subTest(export=export.__name__):
                self.read_bytes.reset_mock()
                response = export()
                self.assertCountEqual(
                    [call.args[0].id for call in self.read_bytes.call_args_list], [file.id for file in owned]
                )
                with ZipFile(BytesIO(response.content)) as archive:
                    files = [name for name in archive.namelist() if name.startswith("oss/")]
                    self.assertCountEqual(files, [f"oss/file/{file.id}" for file in owned])

    def test_batch_export_rejects_mixed_knowledge(self):
        other = Knowledge.objects.create(name="Other")
        ids = [
            str(Document.objects.create(knowledge=knowledge, name="Guide", char_length=0).id)
            for knowledge in (self.knowledge, other)
        ]
        batch = DocumentSerializers.Batch(data={"workspace_id": "default", "knowledge_id": str(self.knowledge.id)})
        for export in (batch.batch_export, batch.batch_export_zip):
            with self.subTest(export=export.__name__), self.assertRaises(AppApiException):
                export({"id_list": ids})
