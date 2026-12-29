"""Knowledge text chunking and document import parsing must not silently lose or reorder data."""

import io
from types import SimpleNamespace

from django.test import SimpleTestCase

from common.chunk.impl.mark_chunk_handle import MarkChunkHandle
from common.handle.base_parse_qa_handle import get_title_row_index_dict
from common.handle.impl.qa.md_parse_qa_handle import MarkdownParseQAHandle


class MarkChunkHandleTests(SimpleTestCase):
    def test_chunks_keep_original_order(self):
        self.assertEqual(MarkChunkHandle().handle(["123456。789。abc"], 5), ["12345", "6。", "789。", "abc"])

    def test_long_sentence_without_early_punctuation_stays_in_order_and_within_size(self):
        text = "a" * 300 + "。tail"
        chunks = MarkChunkHandle().handle([text], 256)
        self.assertTrue(all(len(chunk) <= 256 for chunk in chunks))
        self.assertEqual("".join(chunks), text)

    def test_punctuation_is_counted_in_chunk_size(self):
        chunks = MarkChunkHandle().handle(["1234。6789。"], 5)
        self.assertTrue(all(len(chunk) <= 5 for chunk in chunks))
        self.assertEqual("".join(chunks), "1234。6789。")


class MarkdownParseQAHandleTests(SimpleTestCase):
    def handle_markdown(self, content):
        file = SimpleNamespace(name="qa.md")
        return MarkdownParseQAHandle().handle(file, lambda _file: content.encode("utf-8"), lambda *_args: None)

    def test_table_before_first_sheet_heading_is_not_dropped(self):
        content = (
            "| 分段标题 | 分段内容 | 问题 |\n"
            "| --- | --- | --- |\n"
            "| 标题一 | 内容一 | 问题一 |\n"
            "\n## 第二张表\n"
            "| 分段标题 | 分段内容 | 问题 |\n"
            "| --- | --- | --- |\n"
            "| 标题二 | 内容二 | 问题二 |\n"
        )
        result = self.handle_markdown(content)
        paragraphs = [paragraph for sheet in result for paragraph in sheet["paragraphs"]]
        self.assertEqual([paragraph["title"] for paragraph in paragraphs], ["标题一", "标题二"])

    def test_rows_without_trailing_pipe_keep_last_column(self):
        content = "| 分段标题 | 分段内容 | 问题\n| --- | --- | ---\n| 标题一 | 内容一 | 问题一\n"
        result = self.handle_markdown(content)
        paragraphs = [paragraph for sheet in result for paragraph in sheet["paragraphs"]]
        self.assertEqual(len(paragraphs), 1)
        self.assertEqual(paragraphs[0]["problem_list"], [{"content": "问题一"}])


class TitleRowIndexDictTests(SimpleTestCase):
    def test_non_string_headers_do_not_crash(self):
        import datetime

        result = get_title_row_index_dict(["分段标题", "分段内容", "问题", 2024, datetime.date(2024, 1, 1), None])
        self.assertEqual(result, {"title": 0, "content": 1, "problem_list": 2})


class TableDuplicateHeaderTests(SimpleTestCase):
    def test_xlsx_duplicate_headers_keep_both_columns(self):
        import openpyxl

        from common.handle.impl.table.xlsx_parse_table_handle import XlsxParseTableHandle

        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["备注", "备注", "名称"])
        sheet.append(["first-note", "second-note", "x"])
        buffer = io.BytesIO()
        workbook.save(buffer)

        file = SimpleNamespace(name="table.xlsx")
        result = XlsxParseTableHandle().handle(file, lambda _file: buffer.getvalue(), lambda *_args: None)
        content = result[0]["paragraphs"][0]["content"]
        self.assertIn("first-note", content)
        self.assertIn("second-note", content)


class PdfTocAmbiguousTopTests(SimpleTestCase):
    def test_same_top_on_other_pages_is_not_discarded(self):
        from common.handle.impl.text.pdf_split_handle import PdfSplitHandle

        toc = [(1, "A", 0, 700), (1, "B", 0, 700), (1, "C", 5, 700), (1, "D", 9, 650)]
        result = PdfSplitHandle.discard_ambiguous_destination_tops(toc)
        self.assertEqual(
            result,
            [(1, "A", 0, None), (1, "B", 0, None), (1, "C", 5, 700), (1, "D", 9, 650)],
        )
