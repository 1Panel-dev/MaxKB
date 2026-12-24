from io import BytesIO
from zipfile import ZipFile

from django.core.files.base import ContentFile
from django.test import SimpleTestCase
from openpyxl import Workbook

from common.handle.impl.qa.zip_parse_qa_handle import ZipParseQAHandle
from common.handle.impl.text.zip_split_handle import FileBufferHandle, ZipSplitHandle

PATHS = ("1.png", "11.png", "img/1.png", "图1.png", "流程图1.png")
MARKDOWN = "\n".join(f"![{path}]({path})" for path in PATHS)


def archive(name, content, paths=PATHS):
    data = BytesIO()
    with ZipFile(data, "w") as file:
        file.writestr(name, content)
        for path in paths:
            file.writestr(path, path.encode())
    return data.getvalue()


class ZipImageTests(SimpleTestCase):
    def setUp(self):
        self.saved = []

    def assert_images_linked(self, content):
        self.assertEqual(len(self.saved), len(PATHS))
        ids = {file.meta["content"].decode(): file.id for file in self.saved}
        self.assertEqual(content, "\n".join(f"![{path}](./oss/file/{ids[path]})" for path in PATHS))

    def extract(self, content, paths=PATHS, name="guide.md"):
        data = BytesIO(archive(name, content, paths))
        return ZipSplitHandle().get_documents(data, self.saved.extend)[0]["content"]

    def only_url(self):
        self.assertEqual(len(self.saved), 1)
        return f"./oss/file/{self.saved[0].id}"

    def test_document_upload_links_images_with_overlapping_names(self):
        with ContentFile(archive("guide.md", MARKDOWN), name="guide.zip") as file:
            documents = ZipSplitHandle().handle(
                file, None, False, 4096, FileBufferHandle().get_buffer, self.saved.extend
            )
        self.assert_images_linked(documents[0]["content"][0]["content"])

    def test_document_extract_links_images_with_overlapping_names(self):
        self.assert_images_linked(self.extract(MARKDOWN))

    def test_qa_upload_links_images_with_overlapping_names(self):
        book = Workbook()
        book.active.append(["分段标题", "分段内容", "问题"])
        book.active.append(["title", MARKDOWN, "question"])
        data = BytesIO()
        book.save(data)
        with ContentFile(archive("qa.xlsx", data.getvalue()), name="qa.zip") as file:
            documents = ZipParseQAHandle().handle(file, FileBufferHandle().get_buffer, self.saved.extend)
        self.assert_images_linked(documents[0]["paragraphs"][0]["content"])

    def test_same_path_is_replaced_in_every_link_but_not_in_other_urls(self):
        content = '[![a](1.png)](1.png "title") <a href="1.png"><img src=\'1.png\'></a> ![b](https://example.com/1.png)'
        result = self.extract(content)
        link = self.only_url()
        self.assertEqual(
            result,
            f'[![a]({link})]({link} "title") <a href="{link}"><img src=\'{link}\'></a> ![b](https://example.com/1.png)',
        )

    def test_preserves_prose_titles_code_and_non_link_attributes(self):
        template = (
            'Save "1.png" (1.png). ![screenshot (1.png)]({url} "1.png")\n'
            """<img alt="1.png" title='src="1.png"' data-src="1.png" src="{url}">\n"""
            "`![](1.png)`\n```md\n![](1.png)\n```\n"
            '<img src="https://example.org/shot(1.png)"> ![](//cdn.test/1.png) ![](missing.png)'
        )
        result = self.extract(template.format(url="1.png"))
        self.assertEqual(result, template.format(url=self.only_url()))

    def test_html_uses_the_entire_quoted_attribute_in_either_order(self):
        paths = ["1.png", "1.png (1).png"]
        for order in (paths, paths[::-1]):
            with self.subTest(order=order):
                self.saved.clear()
                result = self.extract("".join(f'<img src="{path}">' for path in order), paths)
                ids = {file.file_name: file.id for file in self.saved}
                self.assertEqual(result, "".join(f'<img src="./oss/file/{ids[path]}">' for path in order))

    def test_nested_links_have_independent_destinations(self):
        result = self.extract('[![a](1.png)](11.png "title") <a href="img/1.png">link</a>')
        urls = {file.meta["content"].decode(): f"./oss/file/{file.id}" for file in self.saved}
        self.assertEqual(set(urls), {"1.png", "11.png", "img/1.png"})
        self.assertEqual(
            result,
            f'[![a]({urls["1.png"]})]({urls["11.png"]} "title") <a href="{urls["img/1.png"]}">link</a>',
        )

    def test_resolves_aliases_and_preserves_angle_brackets_queries_and_fragments(self):
        result = self.extract(
            '![](../1.png) ![](<../1.png>) ![pic][image]\n\n[image]: ../1.png?v=2#detail "title"',
            name="docs/guide.md",
        )
        url = self.only_url()
        self.assertEqual(result, f'![]({url}) ![](<{url}>) ![pic][image]\n\n[image]: {url}?v=2#detail "title"')

    def test_qa_rows_reuse_the_same_file_within_a_document(self):
        csv = "分段标题,分段内容,问题\nfirst,![](1.png),one\nsecond,![](./1.png),two\n"
        with ContentFile(archive("qa.csv", csv), name="qa.zip") as file:
            documents = ZipParseQAHandle().handle(file, FileBufferHandle().get_buffer, self.saved.extend)
        self.assertEqual([p["content"] for p in documents[0]["paragraphs"]], [f"![]({self.only_url()})"] * 2)

    def test_document_batches_keep_separate_ids_for_the_same_archive_member(self):
        data = BytesIO()
        with ZipFile(data, "w") as archive_file:
            for name in ("first.md", "second.md"):
                archive_file.writestr(name, "# First\n![](1.png)\n# Second\n![](./1.png)")
            archive_file.writestr("1.png", b"image")

        batches = list(ZipSplitHandle.iter_batches(data, None, False, 4096, self.saved.extend, batch_size=1))

        self.assertEqual(len(batches), 2)
        self.assertEqual(len(self.saved), 2)
        self.assertNotEqual(self.saved[0].id, self.saved[1].id)
        for (document,), image in zip(batches, self.saved, strict=True):
            paragraphs = document["content"]
            self.assertEqual(len(paragraphs), 2)
            for paragraph in paragraphs:
                self.assertIn(f"![](./oss/file/{image.id})", paragraph["content"])

    def test_html_attribute_whitespace_and_unquoted_sources_are_preserved(self):
        result = self.extract('<img SRC = " 1.png "><img src=1.png>')
        url = self.only_url()
        self.assertEqual(result, f'<img SRC = " {url} "><img src={url}>')

    def test_links_to_sections_in_the_same_document_do_not_hide_the_document(self):
        content = "[Go back](guide.md#intro) [Next](#next)"
        with ContentFile(archive("guide.md", content), name="guide.zip") as file:
            documents = ZipSplitHandle().handle(
                file, None, False, 4096, FileBufferHandle().get_buffer, self.saved.extend
            )
        self.assertEqual([d["name"] for d in documents], ["guide.md"])
        self.assertEqual(documents[0]["content"][0]["content"], content)
        self.assertEqual(self.saved, [])

    def test_markdown_attachments_have_separate_ids_and_are_not_imported_as_documents(self):
        with ContentFile(
            archive("guide.md", "[a](a.md) [data](data.md)", ["a.md", "data.md"]), name="guide.zip"
        ) as file:
            documents = ZipSplitHandle().handle(
                file, None, False, 4096, FileBufferHandle().get_buffer, self.saved.extend
            )
        self.assertEqual([d["name"] for d in documents], ["guide.md"])
        ids = {file.file_name: file.id for file in self.saved}
        self.assertEqual(
            documents[0]["content"][0]["content"],
            f"[a](./oss/file/{ids['a.md']}) [data](./oss/file/{ids['data.md']})",
        )
