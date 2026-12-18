from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from openpyxl import load_workbook

from knowledge.serializers.document import DocumentSerializers


class ExportSheetNameTests(SimpleTestCase):
    def test_folder_names_duplicates_and_empty_documents_keep_selection_order(self):
        names = ["folder/Manual.md", r"other\\manual.md", "folder/a:b?.txt", "x" * 40, "x" * 39, "empty"]
        documents = [SimpleNamespace(id=i, name=name) for i, name in enumerate(names)]
        paragraphs = [{"id": i, "document_id": i, "content": str(i)} for i in reversed(range(5))]
        export = DocumentSerializers.Operate
        with patch("knowledge.serializers.document.QuerySet") as query:
            query.return_value.filter.return_value = list(reversed(documents))
            selected = DocumentSerializers.Batch.get_export_documents("knowledge", [str(doc.id) for doc in documents])
        rows, titles = export.merge_problem(paragraphs, [], selected)
        stream = BytesIO()
        export.get_workbook(rows, titles).save(stream)
        stream.seek(0)
        book = load_workbook(stream)
        self.assertEqual(book.sheetnames, ["Manual.md", "manual.md1", "a_b_.txt", "x" * 31, "x" * 30 + "1", "empty"])
        self.assertEqual([sheet["B2"].value for sheet in book], ["0", "1", "2", "3", "4", None])
