"""Markdown table rendering for CSV/XLS files read through get_content().

get_content() is used by the document-extract node and for files inside ZIP
archives, while handle() is used for direct knowledge-base imports. Both
paths must escape pipe characters in cells, otherwise a cell containing "|"
shifts every following column of the rendered Markdown table.
"""

import io

import xlwt
from django.test import SimpleTestCase

from common.handle.impl.text.csv_split_handle import CsvSplitHandle
from common.handle.impl.text.xls_split_handle import XlsSplitHandle


def make_xls(rows):
    book = xlwt.Workbook()
    sheet = book.add_sheet("Sheet1")
    for row_index, row in enumerate(rows):
        for column_index, value in enumerate(row):
            sheet.write(row_index, column_index, value)
    data = io.BytesIO()
    book.save(data)
    data.seek(0)
    return data


class CsvGetContentTests(SimpleTestCase):
    def test_pipe_characters_in_cells_are_escaped(self):
        content = 'name|note,desc\n"a|b","line1\nline2 | pipe"\nplain,ok\n'.encode()

        markdown = CsvSplitHandle().get_content(io.BytesIO(content), lambda images: None)

        self.assertEqual(
            markdown,
            "| name&#124;note | desc |\n| --- | --- |\n| a&#124;b | line1<br>line2 &#124; pipe |\n| plain | ok |",
        )


class XlsGetContentTests(SimpleTestCase):
    def test_pipe_characters_in_cells_are_escaped(self):
        markdown = XlsSplitHandle().get_content(
            make_xls([["name|note", "desc"], ["a|b", "x|y"]]),
            lambda images: None,
        )

        self.assertIn("| name&#124;note | desc |", markdown)
        self.assertIn("| a&#124;b | x&#124;y |", markdown)

    def test_numeric_header_and_zero_cells_are_kept(self):
        markdown = XlsSplitHandle().get_content(
            make_xls([[2026, "count"], ["item", 0]]),
            lambda images: None,
        )

        self.assertNotIn("error:", markdown)
        self.assertIn("| 2026.0 | count |", markdown)
        self.assertIn("| item | 0.0 |", markdown)
