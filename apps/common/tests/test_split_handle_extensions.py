"""Upload-accepted .htm/.markdown files must be claimed by their split handlers.

The document upload UI accepts ``.htm`` and ``.markdown`` alongside ``.html``
and ``.md``, but the handlers only claimed the latter pair. A direct ``.htm``
upload fell back to raw-text parsing (HTML tags in the chunks), and an ASCII
``.htm``/``.markdown`` member inside a ZIP was claimed by no handler and
silently dropped.
"""

from types import SimpleNamespace

from django.test import SimpleTestCase

from common.handle.impl.text.html_split_handle import HTMLSplitHandle
from common.handle.impl.text.text_split_handle import TextSplitHandle


def ascii_buffer(file):
    return b"# Guide\n\nhello world\n"


class SplitHandleExtensionTests(SimpleTestCase):
    def test_html_handle_claims_htm_and_html(self):
        handle = HTMLSplitHandle()
        for name in ("page.htm", "page.HTM", "page.html", "page.HTML"):
            with self.subTest(name=name):
                self.assertTrue(handle.support(SimpleNamespace(name=name), ascii_buffer))
        self.assertFalse(handle.support(SimpleNamespace(name="page.html.bak"), ascii_buffer))

    def test_text_handle_claims_markdown_and_md(self):
        handle = TextSplitHandle()
        for name in ("guide.markdown", "guide.MARKDOWN", "guide.md", "guide.txt"):
            with self.subTest(name=name):
                self.assertTrue(handle.support(SimpleNamespace(name=name), ascii_buffer))

    def test_htm_upload_is_parsed_as_html_not_raw_markup(self):
        buffer = b"<html><body><h1>Guide</h1><p>hello world</p></body></html>"
        result = HTMLSplitHandle().handle(
            SimpleNamespace(name="page.htm"), None, False, 1000, lambda file: buffer, None
        )
        contents = [paragraph["content"] for paragraph in result["content"]]
        self.assertTrue(contents)
        self.assertNotIn("<h1>", "".join(contents))
        self.assertIn("hello world", "".join(contents))

    def test_markdown_upload_keeps_heading_title(self):
        result = TextSplitHandle().handle(SimpleNamespace(name="guide.markdown"), None, False, 1000, ascii_buffer, None)
        self.assertEqual([paragraph["title"].strip() for paragraph in result["content"]], ["Guide"])
