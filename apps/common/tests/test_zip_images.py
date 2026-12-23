from io import BytesIO
from zipfile import ZipFile

from django.core.files.base import ContentFile
from django.test import SimpleTestCase
from openpyxl import Workbook

from common.handle.impl.qa.zip_parse_qa_handle import ZipParseQAHandle
from common.handle.impl.text.zip_split_handle import FileBufferHandle, ZipSplitHandle

# Each short path is also the end of a longer one.
PATHS = ["1.png", "11.png", "img/1.png", "图1.png", "流程图1.png"]
MARKDOWN = "\n".join(f"![{path}]({path})" for path in PATHS)


def archive(name, content):
    data = BytesIO()
    with ZipFile(data, "w") as file:
        file.writestr(name, content)
        for path in PATHS:
            file.writestr(path, path.encode())
    return data.getvalue()


class ZipImageTests(SimpleTestCase):
    def setUp(self):
        self.saved = []

    def assert_images_linked(self, content):
        ids = {file.meta["content"].decode(): file.id for file in self.saved}
        self.assertEqual(content, "\n".join(f"![{path}](./oss/file/{ids[path]})" for path in PATHS))

    def test_document_upload_links_images_with_overlapping_names(self):
        with ContentFile(archive("guide.md", MARKDOWN), name="guide.zip") as file:
            documents = ZipSplitHandle().handle(
                file, None, False, 4096, FileBufferHandle().get_buffer, self.saved.extend
            )
        self.assert_images_linked(documents[0]["content"][0]["content"])

    def test_document_extract_links_images_with_overlapping_names(self):
        documents = ZipSplitHandle().get_documents(BytesIO(archive("guide.md", MARKDOWN)), self.saved.extend)
        self.assert_images_linked(documents[0]["content"])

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
        documents = ZipSplitHandle().get_documents(BytesIO(archive("guide.md", content)), self.saved.extend)
        link = documents[0]["content"].split("](")[1].split(")")[0]
        self.assertIn(link.removeprefix("./oss/file/"), [str(file.id) for file in self.saved])
        self.assertEqual(
            documents[0]["content"],
            f'[![a]({link})]({link} "title") <a href="{link}"><img src=\'{link}\'></a> ![b](https://example.com/1.png)',
        )
