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

from django.utils.translation import gettext_lazy as _

from common.exception.app_exception import AppApiException
from common.handle.base_parse_qa_handle import BaseParseQAHandle
from common.handle.impl.qa.csv_parse_qa_handle import CsvParseQAHandle
from common.handle.impl.qa.xls_parse_qa_handle import XlsParseQAHandle
from common.handle.impl.qa.xlsx_parse_qa_handle import XlsxParseQAHandle
from common.handle.impl.zip_links import rewrite_zip_links
from knowledge.models import File


class FileBufferHandle:
    buffer = None

    def get_buffer(self, file):
        if self.buffer is None:
            self.buffer = file.read()
        return self.buffer


split_handles = [XlsParseQAHandle(), XlsxParseQAHandle(), CsvParseQAHandle()]


def file_to_paragraph(file, save_inner_image):
    """
    文件转换为段落列表
    @param file: 文件
    @return: {
      name:文件名
      paragraphs:段落列表
    }
    """
    get_buffer = FileBufferHandle().get_buffer
    for split_handle in split_handles:
        if split_handle.support(file, get_buffer):
            return split_handle.handle(file, get_buffer, save_inner_image)
    raise Exception(_("Unsupported file format"))


def importable_documents(result_list: list, image_list):
    attachments = {image["source_file"] for image in image_list}
    return [
        document
        for document in result_list
        if document["name"] not in attachments and any(row["content"].strip() for row in document["paragraphs"])
    ]


class ZipParseQAHandle(BaseParseQAHandle):
    def handle(self, file, get_buffer, save_image):
        buffer = get_buffer(file)
        bytes_io = io.BytesIO(buffer)
        result = []
        pending_images = []
        # 打开zip文件
        with zipfile.ZipFile(bytes_io, "r") as zip_ref:
            # 获取压缩包中的文件名列表
            files = zip_ref.namelist()
            # 读取压缩包中的文件内容
            for file in files:
                # 跳过 macOS 特有的元数据目录和文件
                if file.endswith("/") or file.startswith("__MACOSX"):
                    continue
                with zip_ref.open(file) as f:
                    # 对文件内容进行处理
                    try:
                        value = file_to_paragraph(f, pending_images.extend)
                        if isinstance(value, list):
                            result.extend(value)
                        else:
                            result.append(value)
                    except Exception:
                        pass
            paths = set(files)
            image_list = []
            for document in result:
                image_list.extend(rewrite_zip_links(document.get("name"), document.get("paragraphs", []), paths))
            result = importable_documents(result, image_list)
            if not result:
                raise AppApiException(
                    500, _("No valid QA files found in the ZIP archive. Check the files and upload the archive again.")
                )
            for image in image_list:
                with zip_ref.open(image.get("source_file")) as f:
                    i = File(
                        id=image.get("image_id"),
                        file_name=os.path.basename(image.get("source_file")),
                        meta={"debug": False, "content": f.read()},
                    )
                    pending_images.append(i)
            save_image(pending_images)
        return result

    def support(self, file, get_buffer):
        file_name: str = file.name.lower()
        if file_name.endswith(".zip") or file_name.endswith(".ZIP"):
            return True
        return False
