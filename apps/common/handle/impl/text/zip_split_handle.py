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
import re
import zipfile
from itertools import batched
from typing import Collection, List
from urllib.parse import urljoin

import uuid_utils.compat as uuid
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
from common.utils.common import parse_md_file_link, parse_md_image, replace_link_path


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


def _collect_file_refs(tokens: list, base_name: str, zip_files: Collection[str], content: str, update_content):
    """
    Process a list of markdown/HTML tokens (image or file-link syntax), resolve paths against
    zip_files, and return (file_list, updated_content).  update_content is a callable(old, new)
    used to patch paths in the paragraph text.
    """
    file_list = []
    for token in tokens:
        # For HTML src tags extract the src value; for markdown extract the (...) part
        src_match = re.search(r'\bsrc=["\']([^"\']+)["\']', token)
        paren_match = re.search(r"\(([^)]*)\)", token)
        if src_match:
            source_path = src_match.group(1).strip()
        elif paren_match:
            source_path = paren_match.group(1).strip().split(" ")[0]
        else:
            continue
        if not source_path:
            continue
        file_path = urljoin(base_name, "." + source_path if source_path.startswith("/") else source_path)
        if file_path not in zip_files:
            continue
        new_id = str(uuid.uuid7())
        file_list.append({"source_file": file_path, "image_id": new_id})
        content = update_content(content, source_path, f"./oss/file/{new_id}")
    return file_list, content


def get_image_list(result_list: list, zip_files: Collection[str]):
    image_file_list = []
    for result in result_list:
        for p in result.get("content", []):
            content: str = p.get("content", "")
            tokens = parse_md_image(content) + parse_md_file_link(content)

            def _update(c, old, new):
                return replace_link_path(c, old, new)

            refs, content = _collect_file_refs(tokens, result.get("name"), zip_files, content, _update)
            image_file_list.extend(refs)
            p["content"] = content

    return image_file_list


def get_image_list_by_content(name: str, content: str, zip_files: Collection[str]):
    tokens = parse_md_image(content) + parse_md_file_link(content)

    def _update(c, old, new):
        return replace_link_path(c, old, new)

    file_list, content = _collect_file_refs(tokens, name, zip_files, content, _update)
    return file_list, content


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
                yield document, get_image_list([document], paths)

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
            for file_content in file_content_list:
                _image_list, content = get_image_list_by_content(
                    file_content.get("name"), file_content.get("content"), files
                )
                file_content["content"] = content
                for image in _image_list:
                    image_list.append(image)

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
