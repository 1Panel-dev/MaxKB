"""Portable ZIPs of standalone images and their editable paragraphs."""

import json
import zlib
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from botocore.exceptions import ClientError
from common.exception.app_exception import AppApiException
from django.core.files.base import ContentFile
from django.db.models import Prefetch
from django.utils.translation import gettext_lazy as _

from knowledge.models import Document, DocumentResourceType, File, FileSourceType, LocalState, Paragraph, ParagraphAsset
from knowledge.services import validate_knowledge_file_size


MANIFEST = "manifest.json"
ARCHIVE_VERSION = 2
MAX_ARCHIVE_IMAGES = 10000


def _image_path(index, file_name):
    return f"images/{index:06d}{Path(file_name).suffix.lower()}"


def _read_original(file):
    try:
        return file.get_bytes()
    except FileNotFoundError as exc:
        raise AppApiException(500, _("Image document has no image file.")) from exc
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") not in {"NoSuchKey", "NotFound", "404"}:
            raise
        raise AppApiException(500, _("Image document has no image file.")) from exc


def write_image_archive(knowledge, destination):
    paragraphs = (
        Paragraph.objects.filter(knowledge=knowledge)
        .exclude(local_state=LocalState.DELETED)
        .only("document_id", "title", "content")
        .order_by("position", "id")
    )
    documents = (
        Document.objects.filter(knowledge=knowledge, resource_type=DocumentResourceType.IMAGE)
        .only("name", "meta")
        .prefetch_related(Prefetch("paragraph_set", queryset=paragraphs, to_attr="image_paragraphs"))
        .order_by("create_time", "id")
    )
    if not documents:
        raise AppApiException(500, _("There are no images to export"))
    # A paragraph can contain other attachments. Only include the original belonging to this document.
    files = {
        (file.source_id, str(file.id)): file
        for file in File.objects.filter(
            source_type=FileSourceType.DOCUMENT, source_id__in=[str(document.id) for document in documents]
        )
    }
    # Inline references can reuse the same file. Only the standalone asset identifies the image paragraph.
    owners = {
        (document_id, file_id): paragraph_id
        for document_id, file_id, paragraph_id in ParagraphAsset.objects.filter(
            knowledge=knowledge,
            document_id__in=[doc.id for doc in documents if len(doc.image_paragraphs) > 1],
            source_asset_key__startswith="standalone:",
        ).values_list("document_id", "file_id", "paragraph_id")
    }
    images = []
    with ZipFile(destination, "w") as archive:
        for index, document in enumerate(documents, 1):
            file_id = document.meta.get("source_file_id") or document.meta.get("image_file_id")
            file = files.get((str(document.id), str(file_id)))
            if not file:
                raise AppApiException(500, _("Image document has no image file."))
            path = _image_path(index, file.file_name)
            owner = owners.get((document.id, file.id))
            paragraphs = document.image_paragraphs
            images.append(
                {
                    "path": path,
                    "name": document.name,
                    "file_name": file.file_name,
                    "paragraphs": [{"title": p.title, "content": p.content} for p in paragraphs]
                    or [{"title": "", "content": ""}],
                    "image_index": next((i for i, p in enumerate(paragraphs) if p.id == owner), 0),
                }
            )
            archive.writestr(path, _read_original(file))
        archive.writestr(MANIFEST, json.dumps({"version": ARCHIVE_VERSION, "images": images}, ensure_ascii=False))


def _text(value, limit):
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise ValueError
    value.encode("utf-8")  # JSON may contain unpaired surrogates that cannot be stored.
    return value


def archive_entry_fields(image, *, legacy=False):
    """Normalize the editable fields from a manifest or a signed preview."""
    name = _text(image["name"], Document.NAME_MAX_LENGTH)
    paragraphs = [image] if legacy else image["paragraphs"]
    index = 0 if legacy else image["image_index"]
    if (
        not name.strip()
        or not isinstance(paragraphs, list)
        or type(index) is not int
        or not 0 <= index < len(paragraphs)
    ):
        raise ValueError
    return {
        "name": name,
        "image_index": index,
        "paragraphs": [{"title": _text(p["title"], 256), "content": _text(p["content"], 102400)} for p in paragraphs],
    }


def _validate_manifest(archive, knowledge, remaining):
    entries = archive.infolist()
    paths = set(archive.namelist())
    if MANIFEST not in paths or len(entries) != len(paths) or len(entries) < 2:
        raise ValueError
    if len(entries) - 1 > remaining:
        raise AppApiException(
            500, _("A maximum of {} images can be imported at a time from ZIP files").format(MAX_ARCHIVE_IMAGES)
        )
    if any(
        entry.orig_filename != entry.filename
        or entry.flag_bits & 1
        or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
        for entry in entries
    ):
        raise ValueError
    if sum(entry.file_size for entry in entries) > knowledge.file_size_limit * 1024 * 1024:
        raise AppApiException(
            500, _("The maximum size of the uploaded file cannot exceed {}MB").format(knowledge.file_size_limit)
        )
    manifest = json.loads(archive.read(MANIFEST).decode("utf-8"))
    if (
        not isinstance(manifest, dict)
        or type(manifest.get("version")) is not int
        or manifest["version"] not in (1, ARCHIVE_VERSION)
    ):
        raise ValueError
    images = manifest["images"]
    if not isinstance(images, list) or len(images) != len(entries) - 1:
        raise ValueError
    # Read only generated member names, never extract paths supplied by the uploader.
    for index, image in enumerate(images, 1):
        name = _text(image["file_name"], 256)
        if not name.strip() or "/" in name or "\\" in name:
            raise ValueError
        path = _image_path(index, name)
        if image["path"] != path or path not in paths:
            raise ValueError
        images[index - 1] = {
            **archive_entry_fields(image, legacy=manifest["version"] == 1),
            "path": path,
            "file_name": name,
        }
    return images


def stage_image_archive(file, knowledge, validate_image, remaining, staging):
    """Stage validated bytes in input order until every ZIP in the batch passes."""
    validate_knowledge_file_size(knowledge, [file])
    content = file.get_bytes()
    validate_knowledge_file_size(knowledge, [ContentFile(content)])
    try:
        with ZipFile(BytesIO(content)) as archive:
            images = _validate_manifest(archive, knowledge, remaining)
            for image in images:
                data = archive.read(image["path"])
                with ContentFile(data, name=image["file_name"]) as upload:
                    image["file_name"] = validate_image(upload, knowledge)
                image["size"] = staging.write(data)
            return images
    except (
        BadZipFile,
        KeyError,
        TypeError,
        ValueError,
        NotImplementedError,
        RecursionError,
        EOFError,
        zlib.error,
    ) as exc:
        raise AppApiException(500, _("Invalid image ZIP. Upload a ZIP exported from the knowledge base.")) from exc
