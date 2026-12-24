# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： text_split_handle.py
@date：2024/3/27 18:19
@desc:
"""

import io
import os
import zipfile
from itertools import batched
from typing import List

from charset_normalizer import detect
from django.utils.translation import gettext_lazy as _
from knowledge.models import File

from common.handle.base_split_handle import BaseSplitHandle
from common.handle.impl.text.csv_split_handle import CsvSplitHandle
from common.handle.impl.text.doc_split_handle import DocSplitHandle
from common.handle.impl.text.html_split_handle import HTMLSplitHandle
from common.handle.impl.text.pdf_split_handle import PdfSplitHandle
from common.handle.impl.text.text_split_handle import TextSplitHandle
from common.handle.impl.text.xls_split_handle import XlsSplitHandle
from common.handle.impl.text.xlsx_split_handle import XlsxSplitHandle
from common.handle.impl.zip_links import rewrite_zip_links


class FileBufferHandle:
    buffer = None

    def get_buffer(self, file):
        if self.buffer is None:
            self.buffer = file.read()
        return self.buffer


default_split_handle = TextSplitHandle()
split_handles = [
    HTMLSplitHandle(),
    DocSplitHandle(),
    PdfSplitHandle(),
    XlsxSplitHandle(),
    XlsSplitHandle(),
    CsvSplitHandle(),
    default_split_handle,
]


def file_to_paragraph(file, pattern_list: List, with_filter: bool, limit: int, save_inner_image):
    get_buffer = FileBufferHandle().get_buffer
    for split_handle in split_handles:
        if split_handle.support(file, get_buffer):
            return split_handle.handle(file, pattern_list, with_filter, limit, get_buffer, save_inner_image)
    raise Exception(_("Unsupported file format"))


def get_file_name(file_name):
    try:
        file_name_code = file_name.encode("cp437")
        charset = detect(file_name_code)["encoding"]
        return file_name_code.decode(charset)
    except Exception:
        return file_name


class ZipSplitHandle(BaseSplitHandle):
    def handle(self, file, pattern_list: List, with_filter: bool, limit: int, get_buffer, save_image):
        with io.BytesIO(get_buffer(file)) as buffer:
            return [
                document
                for batch in self.iter_batches(buffer, pattern_list, with_filter, limit, save_image)
                for document in batch
            ]

    @staticmethod
    def _split_members(archive, names, paths, pattern_list, with_filter, limit, save_image):
        for name in names:
            with archive.open(name) as member:
                try:
                    member.name = get_file_name(member.name)
                    value = file_to_paragraph(member, pattern_list, with_filter, limit, save_image)
                except Exception:
                    continue
            for document in value if isinstance(value, list) else [value]:
                yield document, rewrite_zip_links(document.get("name"), document.get("content", []), paths)

    @staticmethod
    def _can_stream_markdown(archive, names):
        # A link to an earlier document makes it an attachment. For Markdown + image
        # archives a cheap scan can rule this out without splitting the whole archive.
        if not all(name.lower().endswith(".md") for name in names):
            return False
        for name in names:
            data = archive.read(name)
            if b".md" in data.lower() or b"\x00" in data:
                return False
        return True

    @classmethod
    def iter_batches(cls, file, pattern_list, with_filter, limit, save_image, batch_size=50):
        if isinstance(limit, str):
            limit = int(limit)
        if isinstance(with_filter, str):
            with_filter = with_filter.lower() == "true"
        with zipfile.ZipFile(file) as archive:
            paths = archive.namelist()
            names = [
                name
                for name in paths
                if not name.startswith("__MACOSX")
                and not name.lower().endswith(("/", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg"))
            ]
            documents = cls._split_members(archive, names, set(paths), pattern_list, with_filter, limit, save_image)
            if len(names) <= batch_size or not cls._can_stream_markdown(archive, names):
                documents = list(documents)
                attachments = {ref["source_file"] for _, refs in documents for ref in refs}
                documents = (item for item in documents if item[0]["name"] not in attachments)
            for batch in batched(documents, batch_size):
                refs = (ref for _, references in batch for ref in references)
                for group in batched(refs, batch_size):
                    save_image(
                        [
                            File(
                                id=ref["image_id"],
                                file_name=os.path.basename(ref["source_file"]),
                                meta={"debug": False, "content": archive.read(ref["source_file"])},
                            )
                            for ref in group
                        ]
                    )
                yield [document for document, _ in batch]

    def support(self, file, get_buffer):
        file_name: str = file.name.lower()
        if file_name.endswith(".zip") or file_name.endswith(".ZIP"):
            return True
        return False

    def get_content(self, file, save_image):
        return "\n\n".join(document["content"] for document in self.get_documents(file, save_image))

    def get_documents(self, file, save_image, content_handles=None):
        """保留 ZIP 内的文件名和内容边界，同时解析并保存引用的图片。"""
        buffer = file.read() if hasattr(file, "read") else None
        bytes_io = io.BytesIO(buffer) if buffer is not None else io.BytesIO(file)
        image_list = []
        content_handles = split_handles if content_handles is None else content_handles

        with zipfile.ZipFile(bytes_io, "r") as zip_ref:
            files = zip_ref.namelist()
            file_content_list = []
            for inner_name in files:
                if inner_name.endswith("/") or inner_name.startswith("__MACOSX"):
                    continue
                with zip_ref.open(inner_name) as zf:
                    try:
                        real_name = get_file_name(zf.name)
                    except Exception:
                        real_name = zf.name
                    # 为 split_handle 提供可重复读取的 file-like 对象
                    zf.name = real_name
                    get_buffer = FileBufferHandle().get_buffer
                    for split_handle in content_handles:
                        if split_handle.support(zf, get_buffer):
                            row = get_buffer(zf)
                            md_text = split_handle.get_content(io.BytesIO(row), save_image)
                            file_content_list.append({"content": md_text, "name": real_name})
                            break
            paths = set(files)
            for document in file_content_list:
                image_list.extend(rewrite_zip_links(document["name"], [document], paths))

            # 将收集到的图片通过回调保存（一次性）
            if image_list:
                image_mode_list = []
                for image in image_list:
                    with zip_ref.open(image.get("source_file")) as f:
                        i = File(
                            id=image.get("image_id"),
                            file_name=os.path.basename(image.get("source_file")),
                            meta={"debug": False, "content": f.read()},  # 这里的content是二进制数据
                        )
                        image_mode_list.append(i)
                save_image(image_mode_list)

        return file_content_list
