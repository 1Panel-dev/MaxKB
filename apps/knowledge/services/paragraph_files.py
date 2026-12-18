"""Keep files and inline assets usable when paragraphs move between documents."""

from collections import defaultdict

import uuid_utils.compat as uuid
from common.exception.app_exception import AppApiException
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from knowledge.models import ContentOrigin, Document, File, FileSourceType, Paragraph, ParagraphAsset
from knowledge.services import validate_knowledge_file_size
from knowledge.services.file_cleanup import paragraph_file_owners


def _paragraph_owner_in_knowledge(file, knowledge_id):
    return Paragraph.objects.filter(
        id=file.source_id, knowledge_id=knowledge_id, document__knowledge_id=knowledge_id
    ).exists()


def bind_paragraph_image_files(assets) -> int:
    """Bind inline image files from any importer, preserving source documents and shared IDs."""
    temporary_types = (
        FileSourceType.TEMPORARY_30_MINUTE,
        FileSourceType.TEMPORARY_120_MINUTE,
        FileSourceType.TEMPORARY_1_DAY,
    )
    owners = {}
    for asset in assets:
        if not str(asset.source_asset_key).startswith("standalone:"):
            owners.setdefault(str(asset.file_id), asset)
    if not owners:
        return 0
    with transaction.atomic():
        source_file_ids = {
            str(file_id)
            for file_id in Document.objects.filter(meta__source_file_id__in=list(owners)).values_list(
                "meta__source_file_id", flat=True
            )
        }
        files = list(
            File.objects.select_for_update()
            .filter(
                id__in=owners.keys() - source_file_ids,
                source_type__in=[
                    FileSourceType.KNOWLEDGE,
                    FileSourceType.DOCUMENT,
                    FileSourceType.PARAGRAPH,
                    *temporary_types,
                ],
            )
            .order_by("id")
        )
        # Check the persisted relationships and uploader in one query per knowledge base.
        asset_ids = defaultdict(list)
        for file in files:
            asset = owners[str(file.id)]
            asset_ids[asset.knowledge_id].append(asset.id)
        saved_owners = {}
        for knowledge_id, ids in asset_ids.items():
            rows = (
                paragraph_file_owners(knowledge_id)
                .filter(id__in=ids)
                .values_list("id", "file_id", "paragraph_id", "document_id", "document__user_id")
            )
            for asset_id, file_id, paragraph_id, document_id, user_id in rows:
                saved_owners[(asset_id, file_id, paragraph_id, document_id)] = user_id
        updated = []
        for file in files:
            asset = owners[str(file.id)]
            key = (asset.id, file.id, asset.paragraph_id, asset.document_id)
            if key not in saved_owners:
                continue
            if file.source_type in temporary_types:
                meta = file.meta or {}
                user_id = saved_owners[key]
                if (
                    meta.get("preview_knowledge_id") != str(asset.knowledge_id)
                    or not user_id
                    or meta.get("user_id") != str(user_id)
                ):
                    continue
            if file.source_type == FileSourceType.KNOWLEDGE and file.source_id != str(asset.knowledge_id):
                continue
            if (
                file.source_type == FileSourceType.DOCUMENT
                and not Document.objects.filter(id=file.source_id, knowledge_id=asset.knowledge_id).exists()
            ):
                continue
            if file.source_type == FileSourceType.PARAGRAPH and (
                ParagraphAsset.objects.filter(file_id=file.id, paragraph_id=file.source_id).exists()
                or not _paragraph_owner_in_knowledge(file, asset.knowledge_id)
            ):
                continue
            file.source_type = FileSourceType.PARAGRAPH
            file.source_id = str(asset.paragraph_id)
            updated.append(file)
        return File.objects.bulk_update(updated, ["source_type", "source_id"], batch_size=500)


def preserve_incoming_image_files(paragraph_ids, knowledge_id, incoming_paragraphs):
    """Stage reused files before source-authoritative sync deletes their old paragraphs."""
    paragraph_ids = [str(paragraph_id) for paragraph_id in paragraph_ids]
    file_ids = _referenced_file_ids(incoming_paragraphs)
    if paragraph_ids and file_ids:
        image_ids = (
            paragraph_file_owners(knowledge_id)
            .filter(file_id__in=file_ids, paragraph_id__in=paragraph_ids)
            .values("file_id")
        )
        File.objects.filter(id__in=image_ids, source_type=FileSourceType.PARAGRAPH, source_id__in=paragraph_ids).update(
            source_type=FileSourceType.KNOWLEDGE, source_id=str(knowledge_id)
        )


def _replace_file_ids(value, replacements):
    if isinstance(value, str):
        for source_id, target_id in replacements.items():
            value = value.replace(source_id, target_id)
        return value
    if isinstance(value, list):
        return [_replace_file_ids(item, replacements) for item in value]
    if isinstance(value, dict):
        return {key: _replace_file_ids(item, replacements) for key, item in value.items()}
    return value


def _referenced_file_ids(value):
    from knowledge.services.paragraph_assets import FILE_REFERENCE_PATTERN

    if isinstance(value, str):
        return {match.group("file_id") for match in FILE_REFERENCE_PATTERN.finditer(value)}
    if isinstance(value, list):
        return set().union(*(_referenced_file_ids(item) for item in value))
    if isinstance(value, dict):
        result = {str(value["file_id"])} if value.get("file_id") else set()
        return result.union(*(_referenced_file_ids(item) for item in value.values()))
    return set()


def _belongs_to_migrating_paragraph(file, paragraph, moving_ids, target_document_id, target_knowledge_id):
    owner_id = str(file.source_id)
    if file.source_type == FileSourceType.PARAGRAPH:
        return owner_id in moving_ids or (
            _paragraph_owner_in_knowledge(file, paragraph.knowledge_id)
            and paragraph_file_owners(paragraph.knowledge_id)
            .filter(file_id=file.id, paragraph_id=paragraph.id)
            .exists()
        )
    if file.source_type == FileSourceType.DOCUMENT:
        return owner_id in {str(paragraph.document_id), str(target_document_id)}
    if file.source_type == FileSourceType.KNOWLEDGE:
        return owner_id in {str(paragraph.knowledge_id), str(target_knowledge_id)}
    return False


def detach_shared_paragraph_images(paragraphs, target_knowledge_id):
    """Keep shared images in both knowledge bases when their paragraphs move."""
    paragraphs = [paragraph for paragraph in paragraphs if str(paragraph.knowledge_id) != str(target_knowledge_id)]
    if not paragraphs:
        return
    knowledge_id = paragraphs[0].knowledge_id
    paragraph_ids = [paragraph.id for paragraph in paragraphs]
    moving_ids = {str(paragraph_id) for paragraph_id in paragraph_ids}
    asset_files = ParagraphAsset.objects.filter(paragraph_id__in=paragraph_ids).values("file_id")
    files = (
        File.objects.select_for_update().filter(id__in=asset_files, source_type=FileSourceType.PARAGRAPH).order_by("id")
    )
    for file in files:
        if file.source_id not in moving_ids and not _paragraph_owner_in_knowledge(file, knowledge_id):
            raise AppApiException(500, _("File does not belong to the migrated paragraph"))
        owners = paragraph_file_owners(knowledge_id).filter(file_id=file.id)
        retained_owner = (
            owners.exclude(paragraph_id__in=paragraph_ids)
            .order_by("paragraph_id")
            .values_list("paragraph_id", flat=True)
            .first()
        )
        if retained_owner is None and file.source_id in moving_ids:
            continue
        moving_assets = owners.filter(paragraph_id__in=paragraph_ids)
        moving_owner = moving_assets.order_by("paragraph_id").values_list("paragraph_id", flat=True).first()
        if moving_owner is None:
            continue
        meta = {**(file.meta or {}), "knowledge_id": str(target_knowledge_id)}
        if file.storage_type == "seaweedfs":
            meta["seaweedfs_key"] = meta.get("seaweedfs_key", f"files/{file.id}")
        copied = File(
            file_name=file.file_name,
            file_size=file.file_size,
            sha256_hash=file.sha256_hash,
            source_type=FileSourceType.PARAGRAPH,
            source_id=str(moving_owner),
            storage_type=file.storage_type,
            loid=file.loid,
            meta=meta,
        )
        # Only the ownership record changes; both files keep referencing the same stored bytes.
        File.objects.bulk_create([copied])
        replacements = {str(file.id): str(copied.id)}
        for paragraph in paragraphs:
            for field in ("content", "content_schema", "source_snapshot", "chunks"):
                setattr(paragraph, field, _replace_file_ids(getattr(paragraph, field), replacements))
            paragraph.save(update_fields=["content", "content_schema", "source_snapshot", "chunks", "update_time"])
        moving_assets.update(file_id=copied.id)
        if file.source_id in moving_ids:
            File.objects.filter(id=file.id).update(source_id=str(retained_owner))


def migrate_paragraph_files(paragraphs, target_document_id, target_knowledge):
    paragraphs = list(paragraphs)
    if not paragraphs:
        return
    detach_shared_paragraph_images(paragraphs, target_knowledge.id)
    paragraph_ids = {str(paragraph.id) for paragraph in paragraphs}
    assets = list(
        ParagraphAsset.objects.filter(paragraph_id__in=paragraph_ids).only(
            "paragraph_id", "file_id", "source_asset_key"
        )
    )
    assets_by_paragraph = defaultdict(list)
    for asset in assets:
        assets_by_paragraph[str(asset.paragraph_id)].append(asset)

    referenced_ids = set().union(
        *(
            _referenced_file_ids(
                [paragraph.content, paragraph.content_schema, paragraph.source_snapshot, paragraph.chunks]
            )
            for paragraph in paragraphs
        )
    )
    referenced_ids.update(str(asset.file_id) for asset in assets)
    files = list(
        File.objects.filter(
            Q(id__in=referenced_ids) | Q(source_type=FileSourceType.PARAGRAPH, source_id__in=paragraph_ids)
        )
    )
    files_by_id = {str(file.id): file for file in files}
    references_by_paragraph = {}
    for paragraph in paragraphs:
        paragraph_id = str(paragraph.id)
        file_ids = _referenced_file_ids(
            [paragraph.content, paragraph.content_schema, paragraph.source_snapshot, paragraph.chunks]
        )
        file_ids.update(str(asset.file_id) for asset in assets_by_paragraph[paragraph_id])
        for file_id in file_ids:
            file = files_by_id.get(file_id)
            if file is not None and not _belongs_to_migrating_paragraph(
                file, paragraph, paragraph_ids, target_document_id, target_knowledge.id
            ):
                raise AppApiException(500, _("File does not belong to the migrated paragraph"))
        references_by_paragraph[paragraph_id] = file_ids
    if any(str(paragraph.knowledge_id) != str(target_knowledge.id) for paragraph in paragraphs):
        validate_knowledge_file_size(target_knowledge, files)

    for paragraph in paragraphs:
        paragraph_id = str(paragraph.id)
        replacements = {}
        for file_id in references_by_paragraph[paragraph_id]:
            file = files_by_id.get(file_id)
            if file is None:
                continue
            if (
                file.source_type == FileSourceType.PARAGRAPH
                and (str(file.source_id) in paragraph_ids or str(paragraph.knowledge_id) == str(target_knowledge.id))
                or file.source_type == FileSourceType.DOCUMENT
                and str(file.source_id) == str(target_document_id)
                or file.source_type == FileSourceType.KNOWLEDGE
                and str(file.source_id) == str(target_knowledge.id)
            ):
                continue
            content = file.get_bytes()
            copied = File(
                id=uuid.uuid7(),
                file_name=file.file_name,
                source_type=FileSourceType.PARAGRAPH,
                source_id=paragraph_id,
                meta={
                    **{key: value for key, value in (file.meta or {}).items() if key in {"mime_type", "content_type"}},
                    "original_size": len(content),
                },
            )
            copied.save(content)
            replacements[file_id] = str(copied.id)

        asset_keys = {}
        for asset in assets_by_paragraph[paragraph_id]:
            # Inline keys are scoped to the source document. Standalone images also use
            # their key prefix to distinguish the original image from inline references.
            old_key = asset.source_asset_key
            asset.source_asset_key = f"standalone:{asset.id}" if old_key.startswith("standalone:") else str(asset.id)
            asset_keys[str(asset.id)] = asset.source_asset_key
            asset.file_id = replacements.get(str(asset.file_id), asset.file_id)
            asset.document_id = target_document_id
            asset.knowledge_id = target_knowledge.id
            asset.origin = ContentOrigin.MANUAL

        schema_changed = False
        for block in paragraph.content_schema or []:
            if isinstance(block, dict) and block.get("type") == "image":
                key = asset_keys.get(block.get("asset_id"))
                if key and block.get("source_asset_key") != key:
                    block["source_asset_key"] = key
                    schema_changed = True
        if replacements:
            paragraph.content = _replace_file_ids(paragraph.content, replacements)
            paragraph.content_schema = _replace_file_ids(paragraph.content_schema, replacements)
            paragraph.source_snapshot = _replace_file_ids(paragraph.source_snapshot, replacements)
            paragraph.chunks = _replace_file_ids(paragraph.chunks, replacements)
            paragraph.save(update_fields=["content", "content_schema", "source_snapshot", "chunks", "update_time"])
        elif schema_changed:
            paragraph.save(update_fields=["content_schema", "update_time"])

    ParagraphAsset.objects.bulk_update(assets, ["document", "knowledge", "origin", "source_asset_key", "file"])
