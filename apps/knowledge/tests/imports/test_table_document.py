import csv
import io
import zipfile

import openpyxl
import xlwt
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from common.exception.app_exception import AppApiException
from django.core.files.base import ContentFile
from django.test import SimpleTestCase
from django.utils.translation import override
from knowledge.serializers.document import DocumentInstanceFileIdsSerializer, DocumentSerializers
from rest_framework import serializers


class UploadedDocumentFileTestsMixin:
    def setUp(self):
        self.knowledge_id = uuid4()
        self.user_id = uuid4()
        self.creator = DocumentSerializers.Create(
            data={"knowledge_id": self.knowledge_id, "workspace_id": "default", "user_id": self.user_id}
        )

        serializers.Serializer.is_valid(self.creator, raise_exception=True)

    def source(self, name="table.csv"):
        source = MagicMock()
        source.id = uuid4()
        source.file_name = name
        source.file_size = 10
        source.size = None
        source.meta = {}
        source.get_bytes.return_value = self.csv_bytes
        return source

    def save(self, payload):
        return getattr(self.creator, self.save_method)(payload)

    def test_invalid_id_lists(self):
        file_id = str(uuid4())
        for payload in ({}, {"file_id_list": []}, {"file_id_list": ["invalid"]}, {"file_id_list": [file_id, file_id]}):
            with self.subTest(payload=payload):
                self.assertFalse(DocumentInstanceFileIdsSerializer(data=payload).is_valid())

    def test_reuses_uploaded_sources_in_request_order(self):
        first, second = self.source("first.csv"), self.source("second.csv")
        knowledge = SimpleNamespace(file_size_limit=10)
        with (
            patch.object(self.creator, "is_valid"),
            patch("knowledge.serializers.document.QuerySet") as queryset,
            patch("knowledge.serializers.document.DocumentSerializers.Batch") as batch,
            patch.object(
                self.creator, self.parse_method, side_effect=[[{"name": "first"}], [{"name": "second"}]]
            ) as parse,
        ):
            queryset.return_value.filter.return_value.first.return_value = knowledge
            queryset.return_value.filter.return_value.__iter__.return_value = [second, first]
            batch.return_value.batch_save.return_value = [{"id": "created"}]
            self.assertEqual(self.save({"file_id_list": [str(first.id), str(second.id)]}), [{"id": "created"}])
            self.assertEqual([call.args[0].name for call in parse.call_args_list], ["first.csv", "second.csv"])
            self.assertEqual([call.kwargs["source_file_id"] for call in parse.call_args_list], [first.id, second.id])
            batch.return_value.batch_save.assert_called_once_with([{"name": "first"}, {"name": "second"}])
            queryset.return_value.filter.return_value.update.assert_not_called()
            condition = queryset.return_value.filter.call_args_list[1].args[0]
            self.assertIn(str(self.user_id), str(condition))
            self.assertIn(str(self.knowledge_id), str(condition))

    def test_missing_or_inaccessible_file_fails_before_reading(self):
        source = self.source()
        with patch.object(self.creator, "is_valid"), patch("knowledge.serializers.document.QuerySet") as queryset:
            queryset.return_value.filter.return_value.first.return_value = SimpleNamespace(file_size_limit=10)
            queryset.return_value.filter.return_value.__iter__.return_value = [source]
            with self.assertRaises(AppApiException):
                self.save({"file_id_list": [str(source.id), str(uuid4())]})
            source.get_bytes.assert_not_called()
            queryset.return_value.filter.return_value.update.assert_not_called()

    def test_wrong_workspace_fails_before_loading_files(self):
        with patch.object(self.creator, "is_valid"), patch("knowledge.serializers.document.QuerySet") as queryset:
            queryset.return_value.filter.return_value.first.return_value = None
            with self.assertRaises(AppApiException):
                self.save({"file_id_list": [str(uuid4())]})
            self.assertEqual(queryset.return_value.filter.call_count, 1)

    def test_size_limit_checks_actual_uncompressed_bytes(self):
        source = self.source()
        source.get_bytes.return_value = b"x" * (1024 * 1024 + 1)
        with patch.object(self.creator, "is_valid"), patch("knowledge.serializers.document.QuerySet") as queryset:
            queryset.return_value.filter.return_value.first.return_value = SimpleNamespace(file_size_limit=1)
            queryset.return_value.filter.return_value.__iter__.return_value = [source]
            with self.assertRaises(AppApiException):
                self.save({"file_id_list": [str(source.id)]})
            queryset.return_value.filter.return_value.update.assert_not_called()

    def test_csv_parser_reuses_id_without_saving_another_source(self):
        source_id = uuid4()
        with patch("knowledge.serializers.document.File") as file_model:
            documents = getattr(self.creator, self.parse_method)(
                ContentFile(self.csv_bytes, name="table.csv"), source_file_id=source_id
            )
            file_model.assert_not_called()
        self.assertEqual(documents[0]["source_file_id"], source_id)
        self.assertEqual(documents[0]["paragraphs"][0], self.expected_paragraph)

    def test_original_upload_still_saves_source(self):
        with patch("knowledge.serializers.document.File") as file_model:
            documents = getattr(self.creator, self.parse_method)(ContentFile(self.csv_bytes, name="table.csv"))
            file_model.return_value.save.assert_called_once_with(self.csv_bytes)
            self.assertEqual(documents[0]["source_file_id"], file_model.call_args.kwargs["id"])

    def test_csv_import_shortens_long_names_without_losing_the_extension(self):
        file = ContentFile(self.csv_bytes, name="文" * 253 + ".csv")
        documents = getattr(self.creator, self.parse_method)(file, source_file_id=uuid4())
        self.assertEqual(len(documents[0]["name"]), 256)
        self.assertTrue(documents[0]["name"].endswith(".csv"))

    def test_unsupported_format_is_rejected(self):
        with self.assertRaises(AppApiException):
            getattr(self.creator, self.parse_method)(ContentFile(b"text", name="table.txt"), source_file_id=uuid4())


class TableDocumentFileTests(UploadedDocumentFileTestsMixin, SimpleTestCase):
    save_method = "save_table_by_file_ids"
    parse_method = "parse_table_file"
    csv_bytes = b"name,value\na,1\n"
    expected_paragraph = {"title": "", "content": "name:a; value:1"}

    def test_xlsx_preserves_duplicate_headers_in_column_order(self):
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.title = "重复表头"
        sheet.append(["商品", "库存", "库存"])
        sheet.append(["A", 3, 7])
        sheet.append(["B", 7, 3])
        sheet.append(["C", None, 0])
        other = workbook.create_sheet("不同表头")
        other.append(["商品", "库存A", "库存B"])
        other.append(["A", 3, 7])
        buffer = io.BytesIO()
        workbook.save(buffer)

        file = ContentFile(buffer.getvalue(), name="stock.xlsx")
        repeated, distinct = self.creator.parse_table_file(file, source_file_id=uuid4())

        self.assertEqual(
            repeated["paragraphs"],
            [
                {"title": "", "content": "商品: A; 库存: 3; 库存: 7"},
                {"title": "", "content": "商品: B; 库存: 7; 库存: 3"},
                {"title": "", "content": "商品: C; 库存: ; 库存: 0"},
            ],
        )
        self.assertEqual(distinct["paragraphs"], [{"title": "", "content": "商品: A; 库存A: 3; 库存B: 7"}])

    def test_xls_preserves_duplicate_headers_with_merged_cells(self):
        workbook = xlwt.Workbook()
        sheet = workbook.add_sheet("库存表")
        for column, header in enumerate(["库存", "商品", "库存"]):
            sheet.write(0, column, header)
        sheet.write_merge(1, 2, 1, 1, "A")
        sheet.write(1, 0, 3)
        sheet.write(1, 2, 7)
        sheet.write(2, 0, 0)
        sheet.write(2, 2, 5)
        buffer = io.BytesIO()
        workbook.save(buffer)

        file = ContentFile(buffer.getvalue(), name="stock.xls")
        (document,) = self.creator.parse_table_file(file, source_file_id=uuid4())

        self.assertEqual(
            document["paragraphs"],
            [
                {"title": "", "content": "库存: 3.0; 商品: A; 库存: 7.0"},
                {"title": "", "content": "库存: 0.0; 商品: A; 库存: 5.0"},
            ],
        )

    def test_csv_quoted_commas_and_newlines_stay_in_their_cells(self):
        file = ContentFile(b'name,notes,qty\nA,red,7\nA,"red,blue",7\nA,"red\nblue",7\n', name="quoted.csv")
        documents = self.creator.parse_table_file(file, source_file_id=uuid4())
        self.assertEqual(
            documents[0]["paragraphs"],
            [
                {"title": "", "content": "name:A; notes:red; qty:7"},
                {"title": "", "content": "name:A; notes:red,blue; qty:7"},
                {"title": "", "content": "name:A; notes:red\nblue; qty:7"},
            ],
        )

    def test_csv_quoted_headers_escaped_quotes_and_blank_lines(self):
        file = ContentFile(b'"item,name",notes,qty\r\nA,"say ""hi""\r\nagain",7\r\n\r\nB,,0\r\n', name="table.csv")
        documents = self.creator.parse_table_file(file, source_file_id=uuid4())
        self.assertEqual(
            documents[0]["paragraphs"],
            [
                {"title": "", "content": 'item,name:A; notes:say "hi"\r\nagain; qty:7'},
                {"title": "", "content": "item,name:B; notes:; qty:0"},
            ],
        )

    def test_csv_oversized_field_rejects_import_instead_of_creating_an_empty_document(self):
        notes = b"x" * (csv.field_size_limit() + 1)
        file = ContentFile(b'name,notes\nA,red\nB,"' + notes + b'"\n', name="large.csv")
        with self.assertRaises(serializers.ValidationError):
            self.creator.parse_table_file(file, source_file_id=uuid4())


class QaDocumentFileTests(UploadedDocumentFileTestsMixin, SimpleTestCase):
    save_method = "save_qa_by_file_ids"
    parse_method = "parse_qa_file"
    csv_bytes = b'title,content,questions\nFAQ,Answer,"Question one\nQuestion two"\n'
    expected_paragraph = {
        "title": "FAQ",
        "content": "Answer",
        "problem_list": [{"content": "Question one"}, {"content": "Question two"}],
    }

    def test_uploaded_csv_creates_qa_with_questions(self):
        source = self.source()
        with (
            patch.object(self.creator, "is_valid"),
            patch("knowledge.serializers.document.QuerySet") as queryset,
            patch("knowledge.serializers.document.DocumentSerializers.Batch") as batch,
            patch("knowledge.serializers.document.File") as file_model,
        ):
            queryset.return_value.filter.return_value.first.return_value = SimpleNamespace(file_size_limit=10)
            queryset.return_value.filter.return_value.__iter__.return_value = [source]
            batch.return_value.batch_save.return_value = [{"id": "created"}]
            self.assertEqual(self.save({"file_id_list": [str(source.id)]}), [{"id": "created"}])
            batch.return_value.batch_save.assert_called_once_with(
                [{"name": source.file_name, "paragraphs": [self.expected_paragraph], "source_file_id": source.id}]
            )
            file_model.assert_not_called()

    @staticmethod
    def qa_zip(members):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, content in members.items():
                archive.writestr(name, content)
        return buffer.getvalue()

    def test_zip_without_qa_content_rejects_import_before_batch_save(self):
        for members in (
            {"readme.txt": b"Instructions"},
            {},
            {"docs/": b"", "__MACOSX/qa.csv": self.csv_bytes, "image.png": b"image"},
            {"empty.csv": b"title,content,questions\n"},
            {"blank.csv": b"title,content,questions\nFAQ,   ,Question\n"},
            {"a.csv": b"content\n[link](b.csv)\n", "b.csv": b"content\n[link](a.csv)\n"},
        ):
            source = self.source("qa.ZIP")
            source.get_bytes.return_value = self.qa_zip(members)
            with (
                self.subTest(members=list(members)),
                override("en"),
                patch.object(
                    self.creator, "_get_uploaded_files", return_value=(SimpleNamespace(file_size_limit=1), [source])
                ),
                patch.object(self.creator, "save_image") as save_image,
                patch("knowledge.serializers.document.DocumentSerializers.Batch") as batch,
            ):
                with self.assertRaises(AppApiException) as raised:
                    self.save({"file_id_list": [str(source.id)]})
                self.assertEqual(raised.exception.code, 500)
                self.assertIn("No valid QA files", str(raised.exception.message))
                save_image.assert_not_called()
                batch.assert_not_called()

    def test_multipart_zip_without_qa_content_does_not_save_source(self):
        file = ContentFile(self.qa_zip({"readme.txt": b"Instructions"}), name="qa.zip")
        with patch("knowledge.serializers.document.File") as file_model:
            with self.assertRaises(AppApiException):
                self.creator.parse_qa_file(file)
            file_model.assert_not_called()

    def test_mixed_zip_imports_only_sheets_with_answers_and_allows_optional_questions(self):
        workbook = openpyxl.Workbook()
        workbook.active.append(["title", "content", "questions"])
        sheet = workbook.create_sheet("Answers")
        sheet.append(["title", "content", "questions"])
        sheet.append(["FAQ", 0, None])
        buffer = io.BytesIO()
        workbook.save(buffer)
        archive = self.qa_zip({"readme.txt": b"Instructions", "docs/qa.xlsx": buffer.getvalue()})

        documents = self.creator.parse_qa_file(ContentFile(archive, name="qa.zip"), source_file_id=uuid4())

        self.assertEqual([doc["name"] for doc in documents], ["Answers"])
        self.assertEqual(documents[0]["paragraphs"], [{"title": "FAQ", "content": "0", "problem_list": []}])

    def test_zip_documents_share_uploaded_source_id(self):
        archive = self.qa_zip({"first.csv": self.csv_bytes, "second.csv": self.csv_bytes})
        source_id = uuid4()
        with patch("knowledge.serializers.document.File") as file_model:
            documents = self.creator.parse_qa_file(ContentFile(archive, name="qa.zip"), source_file_id=source_id)
            file_model.assert_not_called()
        self.assertEqual([doc["name"] for doc in documents], ["first.csv", "second.csv"])
        for document in documents:
            self.assertEqual(document["source_file_id"], source_id)
            self.assertEqual(document["paragraphs"], [self.expected_paragraph])

    def test_xlsx_sheets_share_uploaded_source_id(self):
        workbook = openpyxl.Workbook()
        workbook.active.title = "first"
        workbook.create_sheet("second")
        for sheet in workbook:
            sheet.append(["title", "content", "questions"])
            sheet.append(["FAQ", "Answer", "Question one\nQuestion two"])
        buffer = io.BytesIO()
        workbook.save(buffer)
        source_id = uuid4()
        with patch("knowledge.serializers.document.File") as file_model:
            documents = self.creator.parse_qa_file(
                ContentFile(buffer.getvalue(), name="qa.xlsx"), source_file_id=source_id
            )
            file_model.assert_not_called()
        self.assertEqual([doc["name"] for doc in documents], ["first", "second"])
        for document in documents:
            self.assertEqual(document["source_file_id"], source_id)
            self.assertEqual(document["paragraphs"], [self.expected_paragraph])
