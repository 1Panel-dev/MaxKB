"""Standalone image resources for general and workflow knowledge bases."""

from contextlib import contextmanager
from functools import partial
from io import BytesIO
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import Dict, Iterable, List
from uuid import UUID

import uuid_utils.compat as uuid
from common.chunk import text_to_chunk
from common.exception.app_exception import AppApiException, BadRequest400, NotFound404
from common.storage.seaweedfs import get_bucket
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps, UnidentifiedImageError

from knowledge.models import (
    AssetProcessStatus,
    ContentOrigin,
    Document,
    DocumentResourceType,
    File,
    FileSourceType,
    Knowledge,
    KnowledgeType,
    LocalState,
    Paragraph,
    ParagraphAsset,
    Problem,
    ProblemParagraphMapping,
    SyncState,
)
from knowledge.services import validate_knowledge_file_size
from knowledge.services.document_name import imported_document_name
from knowledge.services.document_strategy import (
    document_source_hash,
    normalize_document_strategy,
    strategy_hashes,
)
from knowledge.services.file_cleanup import delete_file_object
from knowledge.services.image_archive import MAX_ARCHIVE_IMAGES, archive_entry_fields, stage_image_archive
from knowledge.services.incremental_sync import IncrementalDocumentSync
from knowledge.services.paragraph_assets import resolve_visual_processor


SUPPORTED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
IMAGE_FORMAT_EXTENSIONS = {
    "JPEG": (".jpg", ".jpeg"),
    "PNG": (".png",),
    "WEBP": (".webp",),
    "BMP": (".bmp",),
}
THUMBNAIL_SIZE = 64


def get_image_document_thumbnail(file: File) -> bytes:
    if file.source_type not in (FileSourceType.DOCUMENT, FileSourceType.PARAGRAPH, FileSourceType.KNOWLEDGE):
        raise NotFound404(404, _("File not found"))

    def render() -> bytes:
        source = file.get_bytes()
        try:
            # Stored filenames may have legacy or misspelled extensions. Identify the format from the image bytes.
            with Image.open(BytesIO(source), formats=tuple(IMAGE_FORMAT_EXTENSIONS)) as image:
                image.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE))
                thumbnail = ImageOps.exif_transpose(image).convert("RGBA")
                thumbnail.info.clear()
                buffer = BytesIO()
                thumbnail.save(buffer, format="PNG")
                return buffer.getvalue()
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
            raise NotFound404(404, _("The uploaded file is not a valid image")) from exc

    # Replacing the source can keep its file ID. Key the cache by the stored content version.
    version = file.sha256_hash or file.update_time.isoformat()
    return cache.get_or_set(f"document-thumbnail:{THUMBNAIL_SIZE}:{file.id}:{version}", render, timeout=86400)


def _preview_meta(file: File) -> Dict:
    preview = (file.meta or {}).get("image_preview") or {}
    if not isinstance(preview, dict):
        raise BadRequest400(400, _("Image preview does not exist"))
    return preview


def _archive_entry(file: File) -> Dict:
    # Upload metadata can be supplied by the client. Only group previews created by this server.
    entry = _preview_meta(file).get("archive_entry")
    if entry is None:
        return {}
    try:
        if not isinstance(entry, str):
            raise ValueError
        payload = signing.loads(entry, salt=f"knowledge.image_archive.{file.id}")
        if not isinstance(payload, dict) or not isinstance(payload.get("batch_id"), str):
            raise ValueError
        return {
            **archive_entry_fields(payload, legacy="paragraphs" not in payload),
            "batch_id": str(UUID(payload["batch_id"])),
        }
    except (signing.BadSignature, KeyError, TypeError, ValueError) as exc:
        raise BadRequest400(400, _("Image preview does not exist")) from exc


def _sign_archive_entry(file_id, entry):
    return signing.dumps(entry, salt=f"knowledge.image_archive.{file_id}", compress=True)


@contextmanager
def _preview_transaction():
    objects = {}
    try:
        with transaction.atomic():
            yield objects
    except Exception:
        # Roll back DB rows first. The cleanup helper retains objects still referenced by other files.
        for key, file_id in objects.items():
            delete_file_object(get_bucket(), key, file_id)
        raise


def _recognition_text(preview: Dict) -> str:
    values = [preview.get("caption"), preview.get("ocr_text"), preview.get("description")]
    return "\n".join(str(value).strip() for value in values if value and str(value).strip())


def _preview_paragraphs(file, entry):
    if entry:
        return entry["paragraphs"]
    title = Path(file.file_name).stem
    return [{"title": title, "content": _recognition_text(_preview_meta(file)) or title}]


def _import_parts(file, entry, drafts):
    originals = _preview_paragraphs(file, entry)
    parts = []
    for original, draft in zip(originals, drafts if drafts is not None else originals, strict=True):
        title = draft.get("title", original["title"]) or ""
        content = draft.get("content", original["content"]) or ""
        # Recognition may replace clean text. Restored text must survive reprocessing.
        edited = bool(entry) or title != original["title"] or content != original["content"]
        parts.append(
            {
                "title": title,
                "content": content,
                "local_state": LocalState.MODIFIED if edited else LocalState.CLEAN,
                "problem_list": draft.get("problem_list", []),
            }
        )
    return parts


class ImageDocumentService:
    def __init__(self, workspace_id: str, knowledge_id: str, user_id=None):
        self.workspace_id = workspace_id
        self.knowledge_id = str(knowledge_id)
        self.user_id = user_id

    def get_knowledge(self) -> Knowledge:
        knowledge = QuerySet(Knowledge).filter(id=self.knowledge_id, workspace_id=self.workspace_id).first()
        if knowledge is None:
            raise AppApiException(500, _("Knowledge id does not exist"))
        if knowledge.type not in (KnowledgeType.BASE, KnowledgeType.WORKFLOW):
            raise AppApiException(500, _("Image files are only supported by general and workflow knowledge bases"))
        return knowledge

    @staticmethod
    def _validate_image(file, knowledge: Knowledge) -> str:
        """Validate the bytes and return a filename matching the detected format."""
        extension = Path(file.name).suffix.lower()
        if extension not in SUPPORTED_IMAGE_EXTENSIONS:
            raise AppApiException(
                500,
                _("Unsupported image format. Supported formats: jpg, jpeg, png, webp, bmp"),
            )
        validate_knowledge_file_size(knowledge, [file])
        position = file.tell()
        try:
            image = Image.open(file)
            image_format = image.format
            image.verify()
            extensions = IMAGE_FORMAT_EXTENSIONS.get(image_format)
            if not extensions:
                raise AppApiException(
                    500,
                    _("Unsupported image format. Supported formats: jpg, jpeg, png, webp, bmp"),
                )
            # Downloads and vision requests infer MIME from the stored filename.
            name = file.name if extension in extensions else str(Path(file.name).with_suffix(extensions[0]))
            return imported_document_name(name)
        except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise AppApiException(500, _("The uploaded file is not a valid image")) from exc
        finally:
            file.seek(position)

    @staticmethod
    def _run_visual_processor(file: File, strategy: Dict, workspace_id: str) -> Dict:
        visual = strategy["visual"]
        if not visual["enabled"]:
            return {
                "caption": "",
                "ocr_text": "",
                "description": "",
                "process_status": AssetProcessStatus.SKIPPED,
                "process_error": "",
                "meta": {},
            }
        try:
            processor = resolve_visual_processor(visual, workspace_id)
            if processor is None:
                raise ValueError(_("visual processor adapter is unavailable"))
            asset = ParagraphAsset(file=file, file_id=file.id, position=1)
            output = processor(asset, visual) or {}
            caption = str(output.get("caption") or "")
            return {
                "caption": caption,
                "ocr_text": str(output.get("ocr_text") or ""),
                "description": str(output.get("description") or caption or Path(file.file_name).stem),
                "process_status": AssetProcessStatus.SUCCESS,
                "process_error": "",
                "meta": output.get("meta") if isinstance(output.get("meta"), dict) else {},
            }
        except Exception as exc:
            original_text = Path(file.file_name).stem
            return {
                "caption": "",
                "ocr_text": "",
                "description": original_text,
                "process_status": AssetProcessStatus.FAILURE,
                "process_error": str(exc)[:2000],
                "meta": {},
            }

    @staticmethod
    def serialize_preview(file: File, *, entry=None) -> Dict:
        preview = _preview_meta(file)
        if entry is None:
            entry = _archive_entry(file)
        paragraphs = _preview_paragraphs(file, entry)
        original_size = (file.meta or {}).get("upload_size")
        if original_size is None:
            original_size = (file.meta or {}).get("original_size", file.file_size)
        return {
            "id": str(file.id),
            "preview_id": str(file.id),
            "file_id": str(file.id),
            "source_file_id": str(file.id),
            "resource_type": DocumentResourceType.IMAGE,
            "name": entry.get("name", file.file_name),
            "file_name": file.file_name,
            "file_size": original_size,
            "url": f"./oss/file/{file.id}",
            "caption": preview.get("caption", ""),
            "ocr_text": preview.get("ocr_text", ""),
            "description": preview.get("description", ""),
            "content": paragraphs,
            "char_length": sum(len(p["content"]) for p in paragraphs),
            "process_status": preview.get("process_status", AssetProcessStatus.PENDING),
            "process_error": preview.get("process_error", ""),
            "doc_strategy": preview.get("doc_strategy", {}),
            "imported": bool(preview.get("imported", False)),
            "document_id": preview.get("document_id"),
        }

    def _file_access_filter(self, *, preview=False) -> Q:
        scope = Q(source_type=FileSourceType.KNOWLEDGE, source_id=self.knowledge_id)
        if self.user_id is not None:
            temporary = Q(
                source_type__in=[
                    FileSourceType.TEMPORARY_30_MINUTE,
                    FileSourceType.TEMPORARY_120_MINUTE,
                    FileSourceType.TEMPORARY_1_DAY,
                ],
                meta__user_id=str(self.user_id),
            )
            if preview:
                temporary &= Q(meta__image_preview__knowledge_id=self.knowledge_id)
            scope |= temporary
        return scope

    def _get_preview_file(self, preview_id, *, for_update=False) -> File:
        files = QuerySet(File).filter(self._file_access_filter(preview=True), id=preview_id)
        file = (files.select_for_update() if for_update else files).first()
        if file is None or not _preview_meta(file):
            raise AppApiException(500, _("Image preview does not exist"))
        if _preview_meta(file).get("imported"):
            raise AppApiException(500, _("Image preview has already been imported"))
        return file

    def _complete_preview(self, preview_id, processed: Dict, *, expected_strategy: Dict | None = None) -> None:
        # Lock only the short write-back, never the external vision call. Import/edit/delete
        # may happen while recognition is running, so reload the current preview first.
        with transaction.atomic():
            file = (
                QuerySet(File).filter(self._file_access_filter(preview=True), id=preview_id).select_for_update().first()
            )
            if file is None:
                return
            preview = _preview_meta(file)
            if not preview or preview.get("imported") or preview.get("process_status") != AssetProcessStatus.PENDING:
                return
            if (
                expected_strategy is not None
                and normalize_document_strategy(preview.get("doc_strategy")) != expected_strategy
            ):
                return
            updated = {**preview, **processed}
            for field in preview.get("edited_fields", []):
                if field in ("caption", "ocr_text", "description"):
                    updated[field] = preview.get(field, "")
            QuerySet(File).filter(id=file.id).update(meta={**(file.meta or {}), "image_preview": updated})

    def process_preview(self, preview_id) -> None:
        self.get_knowledge()
        file = QuerySet(File).filter(self._file_access_filter(preview=True), id=preview_id).first()
        if file is None:
            return
        preview = _preview_meta(file)
        if not preview or preview.get("imported") or preview.get("process_status") != AssetProcessStatus.PENDING:
            return
        strategy = normalize_document_strategy(preview.get("doc_strategy"))
        self._complete_preview(
            preview_id, self._run_visual_processor(file, strategy, self.workspace_id), expected_strategy=strategy
        )

    def _enqueue_preview(self, preview_id) -> None:
        from knowledge.tasks import process_image_preview

        try:
            process_image_preview.delay(
                self.workspace_id,
                self.knowledge_id,
                preview_id,
                str(self.user_id) if self.user_id is not None else None,
            )
        except Exception as exc:
            self._complete_preview(
                preview_id,
                {"process_status": AssetProcessStatus.FAILURE, "process_error": str(exc)[:2000]},
            )

    @transaction.atomic
    def create_previews(self, files: Iterable, strategy: Dict | None = None) -> List[Dict]:
        knowledge = self.get_knowledge()
        file_list = list(files)
        if not file_list:
            raise AppApiException(500, _("Please upload at least one image"))
        count_limit = knowledge.file_count_limit
        if len(file_list) > count_limit:
            raise AppApiException(
                500,
                _("A maximum of {} files can be uploaded at a time").format(count_limit),
            )
        normalized_strategy = normalize_document_strategy(strategy)
        file_names = [self._validate_image(upload, knowledge) for upload in file_list]
        previews = []
        for upload, file_name in zip(file_list, file_names):
            content = upload.read()
            upload.seek(0)
            file = File(
                id=uuid.uuid7(),
                file_name=file_name,
                file_size=upload.size,
                source_type=FileSourceType.TEMPORARY_120_MINUTE,
                source_id=FileSourceType.TEMPORARY_120_MINUTE,
                meta={"user_id": str(self.user_id), "upload_size": upload.size},
            )
            file.save(content)
            previews.append(self._initialize_preview(file, normalized_strategy))
        return previews

    def _initialize_preview(self, file: File, strategy: Dict, *, enqueue=True) -> Dict:
        if strategy["visual"]["enabled"]:
            processed = {
                "caption": "",
                "ocr_text": "",
                "description": "",
                "process_status": AssetProcessStatus.PENDING,
                "process_error": "",
                "meta": {},
            }
        else:
            processed = self._run_visual_processor(file, strategy, self.workspace_id)
        preview = {
            **processed,
            "knowledge_id": self.knowledge_id,
            "doc_strategy": strategy,
            "imported": False,
            "document_id": None,
        }
        meta = {**(file.meta or {}), "image_preview": preview}
        QuerySet(File).filter(id=file.id).update(meta=meta)
        file.meta = meta
        if enqueue and strategy["visual"]["enabled"]:
            transaction.on_commit(partial(self._enqueue_preview, str(file.id)), robust=True)
        return self.serialize_preview(file)

    def _get_uploaded_image_files(self, ordered_ids: List[str]) -> Dict[str, File]:
        files = {
            str(file.id): file
            for file in QuerySet(File).filter(self._file_access_filter(), id__in=ordered_ids).select_for_update()
        }
        if len(files) != len(ordered_ids):
            raise AppApiException(500, _("File does not exist or no permission to access"))
        return files

    def _archive_previews(self, images, staging, objects) -> Iterable[Dict]:
        batch_id = str(uuid.uuid7())
        strategy = normalize_document_strategy(None)
        for image in images:
            file_id = uuid.uuid7()
            entry = {key: image[key] for key in ("name", "paragraphs", "image_index")}
            entry["batch_id"] = batch_id
            preview = {
                "archive_entry": _sign_archive_entry(file_id, entry),
                "knowledge_id": self.knowledge_id,
                "doc_strategy": strategy,
                "process_status": AssetProcessStatus.SKIPPED,
            }
            file = File(
                id=file_id,
                file_name=image["file_name"],
                meta={"user_id": str(self.user_id), "image_preview": preview, "upload_size": image["size"]},
            )
            try:
                file.save(staging.read(image["size"]))
            finally:
                # File.save can fail after the object was written but before its row was saved.
                if key := file.meta.get("seaweedfs_key"):
                    objects[key] = file.id
            yield self.serialize_preview(file, entry=entry)

    def create_previews_by_file_ids(
        self, file_ids: Iterable, strategy: Dict | None = None, *, enqueue=True
    ) -> List[Dict]:
        knowledge = self.get_knowledge()
        ordered_ids = [str(file_id) for file_id in file_ids]
        if not ordered_ids or len(ordered_ids) > knowledge.file_count_limit:
            raise AppApiException(500, _("Invalid number of image files"))
        normalized_strategy = normalize_document_strategy(strategy)
        with _preview_transaction() as objects, SpooledTemporaryFile(max_size=8 * 1024 * 1024) as staging:
            files = self._get_uploaded_image_files(ordered_ids)
            source_files = [files[file_id] for file_id in ordered_ids]
            archives = []
            for file in source_files:
                if _preview_meta(file).get("imported"):
                    raise AppApiException(500, _("Image preview has already been imported"))
                if Path(file.file_name).suffix.lower() == ".zip":
                    archives.append(file)
                else:
                    with ContentFile(file.get_bytes(), name=file.file_name) as content:
                        file.file_name = self._validate_image(content, knowledge)

            loose_count = len(source_files) - len(archives)
            remaining = max(0, MAX_ARCHIVE_IMAGES - loose_count)
            staged = {}
            for file in archives:
                staged[file.id] = stage_image_archive(file, knowledge, self._validate_image, remaining, staging)
                remaining -= len(staged[file.id])

            staging.seek(0)
            previews = []
            for file in source_files:
                if file.id in staged:
                    previews.extend(self._archive_previews(staged[file.id], staging, objects))
                    continue
                # Previewing does not transfer ownership or exempt temporary uploads from cleanup.
                QuerySet(File).filter(id=file.id).update(file_name=file.file_name)
                previews.append(self._initialize_preview(file, normalized_strategy, enqueue=enqueue))
            return previews

    def generate_previews_by_file_ids(self, file_ids: Iterable, strategy: Dict | None = None) -> List[Dict]:
        previews = self.create_previews_by_file_ids(file_ids, strategy, enqueue=False)
        # Complete recognition after the preparation transaction releases its file locks.
        for index, preview in enumerate(previews):
            if preview["process_status"] == AssetProcessStatus.PENDING:
                self.process_preview(preview["preview_id"])
                previews[index] = self.get_preview(preview["preview_id"])
        return previews

    def get_preview(self, preview_id) -> Dict:
        self.get_knowledge()
        return self.serialize_preview(self._get_preview_file(preview_id))

    @transaction.atomic
    def update_preview(self, preview_id, values: Dict) -> Dict:
        self.get_knowledge()
        file = self._get_preview_file(preview_id, for_update=True)
        file_name = values.get("name", file.file_name)
        if Path(file_name).suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
            raise AppApiException(500, _("The image name must retain a supported file extension"))
        preview = {**_preview_meta(file)}
        edited_fields = set(preview.get("edited_fields", []))
        for field in ("caption", "ocr_text", "description"):
            if field in values:
                preview[field] = values[field] or ""
                edited_fields.add(field)
        preview["edited_fields"] = sorted(edited_fields)
        entry = _archive_entry(file)
        if entry:
            if "name" in values:
                entry["name"] = file_name
            if any(field in values for field in ("caption", "ocr_text", "description")):
                content = _recognition_text(preview)
                try:
                    Paragraph._meta.get_field("content").run_validators(content)
                except ValidationError as exc:
                    raise BadRequest400(400, exc.messages[0]) from exc
                entry["paragraphs"][entry["image_index"]]["content"] = content
            preview["archive_entry"] = _sign_archive_entry(file.id, entry)
        meta = {**(file.meta or {}), "image_preview": preview}
        QuerySet(File).filter(id=file.id).update(file_name=file_name, meta=meta)
        file.file_name = file_name
        file.meta = meta
        return self.serialize_preview(file, entry=entry)

    @transaction.atomic
    def delete_preview(self, preview_id) -> bool:
        self.get_knowledge()
        file = self._get_preview_file(preview_id, for_update=True)
        file.delete()
        return True

    @transaction.atomic
    def import_previews(
        self, file_ids: Iterable, strategy: Dict | None = None, *, preview_list: List[Dict] | None = None
    ) -> List[str]:
        knowledge = self.get_knowledge()
        ordered_ids = list(dict.fromkeys(str(file_id) for file_id in file_ids))
        if not ordered_ids:
            raise AppApiException(500, _("Please select at least one image preview"))
        limit = knowledge.file_count_limit
        if len(ordered_ids) > max(limit, MAX_ARCHIVE_IMAGES):
            raise AppApiException(500, _("Invalid number of image files"))
        drafts = {str(preview["source_file_id"]): preview["content"] for preview in preview_list or []}
        if preview_list is not None and (len(drafts) != len(preview_list) or set(drafts) != set(ordered_ids)):
            raise AppApiException(500, _("Image preview drafts must match the imported files"))
        files_by_id = self._get_uploaded_image_files(ordered_ids)
        entries = {file_id: _archive_entry(file) for file_id, file in files_by_id.items()}
        # The upload quota counts sources. Batches containing ZIPs also have a total image cap.
        sources = {("zip", entry["batch_id"]) if entry else ("file", file_id) for file_id, entry in entries.items()}
        if len(sources) > limit or (any(entries.values()) and len(ordered_ids) > MAX_ARCHIVE_IMAGES):
            raise AppApiException(500, _("Invalid number of image files"))
        normalized_strategy = normalize_document_strategy(strategy)
        file_names = {}
        # Direct imports use uploaded images; validate the entire batch before creating documents.
        for file_id, file in files_by_id.items():
            preview = _preview_meta(file)
            expected_count = len(entries[file_id]["paragraphs"]) if entries[file_id] else 1
            if file_id in drafts and len(drafts[file_id]) != expected_count:
                raise AppApiException(500, _("Image preview drafts must match the imported files"))
            if preview.get("imported"):
                raise AppApiException(500, _("One or more image previews cannot be imported"))
            if preview.get("knowledge_id", self.knowledge_id) != self.knowledge_id:
                raise AppApiException(500, _("File does not exist or no permission to access"))
            if not preview:
                with ContentFile(file.get_bytes(), name=file.file_name) as content:
                    file_names[file.id] = self._validate_image(content, knowledge)

        document_ids = []
        for file_id in ordered_ids:
            file = files_by_id[file_id]
            preview = _preview_meta(file)
            if not preview:
                file.file_name = file_names[file.id]
                # The embedding worker processes pending assets after import; no preview job is needed.
                self._initialize_preview(file, normalized_strategy, enqueue=False)
                preview = _preview_meta(file)
            strategy = normalize_document_strategy(preview.get("doc_strategy"))
            hashes = strategy_hashes(strategy)
            entry = entries[file_id]
            parts = _import_parts(file, entry, drafts.get(file_id))
            document = Document(
                id=uuid.uuid7(),
                knowledge_id=knowledge.id,
                name=entry.get("name", file.file_name),
                char_length=sum(len(part["content"]) for part in parts),
                user_id=self.user_id,
                type=KnowledgeType.BASE,
                resource_type=DocumentResourceType.IMAGE,
                doc_strategy=strategy,
                source_hash=document_source_hash(parts),
                meta={
                    "source_file_id": str(file.id),
                    "allow_download": True,
                    "image_file_id": str(file.id),
                },
                **hashes,
            )
            document.save()
            image_index = entry.get("image_index", 0)
            paragraphs = self._create_paragraphs(document, parts, image_index, file, strategy["split"]["child_length"])
            ParagraphAsset.objects.create(
                id=uuid.uuid7(),
                knowledge_id=knowledge.id,
                document_id=document.id,
                paragraph_id=paragraphs[image_index].id,
                file_id=file.id,
                position=1,
                origin=ContentOrigin.MANUAL,
                source_asset_key=f"standalone:{file.sha256_hash or file.id}",
                source_hash=file.sha256_hash,
                caption=preview.get("caption", ""),
                ocr_text=preview.get("ocr_text", ""),
                description=preview.get("description", ""),
                sync_state=SyncState.ACTIVE,
                process_status=preview.get("process_status", AssetProcessStatus.PENDING),
                process_error=preview.get("process_error", ""),
                visual_strategy_hash=hashes["visual_strategy_hash"],
                meta={
                    **(preview.get("meta") if isinstance(preview.get("meta"), dict) else {}),
                    "visual_edited_fields": preview.get("edited_fields", []),
                },
            )
            IncrementalDocumentSync(document, strategy)._sync_title_questions(paragraphs)
            imported_preview = {
                **preview,
                "imported": True,
                "document_id": str(document.id),
                "imported_at": timezone.now().isoformat(),
            }
            imported_preview.pop("archive_entry", None)
            file_meta = {**(file.meta or {}), "knowledge_id": self.knowledge_id, "image_preview": imported_preview}
            QuerySet(File).filter(id=file.id).update(
                source_type=FileSourceType.DOCUMENT,
                source_id=str(document.id),
                file_name=file.file_name,
                meta=file_meta,
            )
            document_ids.append(str(document.id))
        return document_ids

    @staticmethod
    def _create_paragraphs(document, parts, image_index, file, child_length):
        preview = _preview_meta(file)
        image_block = {
            "type": "image",
            "file_id": str(file.id),
            "caption": preview.get("caption", ""),
            "ocr_text": preview.get("ocr_text", ""),
            "description": preview.get("description", ""),
        }
        paragraphs = []
        for index, part in enumerate(parts):
            paragraph = Paragraph(
                id=uuid.uuid7(),
                document_id=document.id,
                knowledge_id=document.knowledge_id,
                title=part["title"],
                content=part["content"],
                chunks=text_to_chunk(part["content"], child_length),
                content_schema=[image_block] if index == image_index else [],
                origin=ContentOrigin.MANUAL,
                local_state=part["local_state"],
                position=index + 1,
            )
            paragraph.save()
            paragraphs.append(paragraph)
            for problem_content in dict.fromkeys(problem["content"] for problem in part["problem_list"]):
                problem, _created = Problem.objects.get_or_create(
                    knowledge_id=document.knowledge_id, content=problem_content
                )
                ProblemParagraphMapping.objects.get_or_create(
                    knowledge_id=document.knowledge_id,
                    document_id=document.id,
                    paragraph_id=paragraph.id,
                    problem_id=problem.id,
                )
        return paragraphs
