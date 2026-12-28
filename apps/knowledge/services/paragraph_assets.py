"""Extract and process inline paragraph images without turning them into standalone paragraphs."""

import base64
import json
import mimetypes
import re
from collections import defaultdict
from functools import partial
from typing import Callable, Dict, Iterable, List, Optional

import uuid_utils.compat as uuid
from common.chunk import text_to_chunk
from common.config.embedding_config import ModelManage, VectorStore
from common.exception.app_exception import AppApiException
from common.utils.common import sub_array
from common.utils.rsa_util import rsa_long_decrypt
from common.utils.shared_resource_auth import filter_authorized_ids
from common.utils.tool_code import ToolExecutor
from common.utils.ts_vecto_util import to_ts_vector
from django.contrib.postgres.search import SearchVector
from django.db import transaction
from django.db.models import F, Value
from django.utils.translation import gettext_lazy as _
from langchain_core.messages import HumanMessage
from models_provider.base_model_provider import ModelTypeConst
from models_provider.tools import get_model, get_model_by_id
from tools.models import Tool

from knowledge.models import (
    AssetProcessStatus,
    ContentOrigin,
    Document,
    DocumentResourceType,
    Embedding,
    File,
    FileSourceType,
    Knowledge,
    KnowledgeType,
    LocalState,
    Paragraph,
    ParagraphAsset,
    SourceType,
    SyncState,
    Termbase,
)
from knowledge.services.document_strategy import document_source_hash, normalize_document_strategy, strategy_hashes
from knowledge.services import validate_knowledge_file_size
from knowledge.services.paragraph_files import bind_paragraph_image_files


IMAGE_PATTERN = re.compile(
    r"!\[(?P<caption>(?:\\.|[^\]\\])*)\]\([^)]*/oss/file/(?P<file_id>[0-9a-fA-F-]{32,36})[^)]*\)"
)
FILE_REFERENCE_PATTERN = re.compile(r"/oss/(?:file|image)/(?P<file_id>[0-9a-fA-F-]{32,36})(?![0-9a-fA-F-])")


def validate_paragraph_file_references(knowledge_id, contents: Iterable[str]) -> List[File]:
    file_ids = {
        match.group("file_id") for content in contents for match in FILE_REFERENCE_PATTERN.finditer(content or "")
    }
    if not file_ids:
        return []
    files = list(File.objects.filter(id__in=file_ids))
    if not files:
        return []
    knowledge = Knowledge.objects.filter(id=knowledge_id).first()
    if knowledge is None:
        raise AppApiException(500, _("Knowledge id does not exist"))
    validate_knowledge_file_size(knowledge, files)
    return files


def paragraph_asset_source_key(paragraph: Paragraph, position: int) -> str:
    return f"{paragraph.source_key or paragraph.id}:image:{position}"


def paragraph_content_schema(content: str) -> List[Dict]:
    blocks, cursor = [], 0
    for match in IMAGE_PATTERN.finditer(content or ""):
        if match.start() > cursor:
            blocks.append({"type": "text", "content": content[cursor : match.start()]})
        blocks.append(
            {
                "type": "image",
                "file_id": match.group("file_id"),
                "caption": match.group("caption") or "",
                "description": "",
                "raw": match.group(0),
            }
        )
        cursor = match.end()
    if cursor < len(content or ""):
        blocks.append({"type": "text", "content": content[cursor:]})
    return blocks or [{"type": "text", "content": content or ""}]


def _description_caption(description: str) -> str:
    return re.sub(r"([\\\[\]])", r"\\\1", " ".join(description.strip().splitlines()))


def content_with_visual_descriptions(content: str, schema: List[Dict]) -> str:
    """Apply recorded recognition results to a source snapshot for sync comparison."""
    images = [block for block in schema if block.get("type") == "image"]
    matches = list(IMAGE_PATTERN.finditer(content))
    for match, image in reversed(list(zip(matches, images))):
        description = image.get("description") or ""
        if match.group("file_id") == image.get("file_id") and description.strip():
            start, end = match.span("caption")
            content = content[:start] + _description_caption(description) + content[end:]
    return content


@transaction.atomic
def sync_paragraph_assets(
    paragraphs: Iterable[Paragraph],
    visual_strategy_hash: str = "",
    *,
    create_with_asset_status: AssetProcessStatus | None = None,
) -> List[ParagraphAsset]:
    """Reconcile existing assets, or insert unsaved paragraphs and their initial assets together."""
    paragraphs = list(paragraphs)
    if not paragraphs:
        return []

    files_by_id = {}
    for knowledge_id in {paragraph.knowledge_id for paragraph in paragraphs}:
        files = validate_paragraph_file_references(
            knowledge_id, (paragraph.content for paragraph in paragraphs if paragraph.knowledge_id == knowledge_id)
        )
        if create_with_asset_status is not None:
            files_by_id.update((file.id, file) for file in files)

    document_ids = {paragraph.document_id for paragraph in paragraphs}
    touched_paragraph_ids = {paragraph.id for paragraph in paragraphs}
    existing_assets = (
        []
        if create_with_asset_status is not None
        else list(
            ParagraphAsset.objects.select_for_update()
            .select_related("paragraph")
            .filter(document_id__in=document_ids)
            .order_by("document_id", "paragraph_id", "position", "id")
        )
    )
    existing_keys = {(asset.document_id, asset.source_asset_key) for asset in existing_assets if asset.source_asset_key}
    claimed_ids = set()
    plans = []
    schemas = {}

    def available_assets(paragraph, origin):
        return [
            asset
            for asset in existing_assets
            if asset.document_id == paragraph.document_id
            and asset.origin == origin
            and asset.id not in claimed_ids
            and (
                asset.paragraph_id == paragraph.id
                or (
                    origin == ContentOrigin.SYNCED
                    and (
                        asset.paragraph_id in touched_paragraph_ids
                        or not asset.paragraph.is_active
                        or asset.paragraph.sync_state == SyncState.REMOTE_DELETED
                    )
                )
            )
        ]

    def unique_source_key(paragraph, desired_key, file_hash):
        candidate = desired_key[:512]
        index = 1
        while (paragraph.document_id, candidate) in existing_keys:
            suffix = f":{(file_hash or 'asset')[:12]}:{index}"
            candidate = f"{desired_key[: 512 - len(suffix)]}{suffix}"
            index += 1
        existing_keys.add((paragraph.document_id, candidate))
        return candidate

    # Match every image before applying remote-delete markers. This allows an image to move
    # between changed paragraphs while retaining its ParagraphAsset id and recall history.
    for paragraph in paragraphs:
        schema = paragraph_content_schema(paragraph.content)
        standalone_blocks = [
            {
                "type": "image",
                "file_id": str(asset.file_id),
                "caption": asset.caption,
                "source_asset_key": asset.source_asset_key,
            }
            for asset in existing_assets
            if asset.paragraph_id == paragraph.id and str(asset.source_asset_key).startswith("standalone:")
        ]
        schema = standalone_blocks + schema
        schemas[paragraph.id] = schema
        image_position = 0
        for block in schema:
            if block["type"] != "image":
                continue
            image_position += 1
            if create_with_asset_status is not None:
                file = files_by_id.get(uuid.UUID(block["file_id"]))
            else:
                file = File.objects.filter(id=block["file_id"]).first()
            if file is None:
                continue
            origin = ContentOrigin.SYNCED if paragraph.origin == ContentOrigin.SYNCED else ContentOrigin.MANUAL
            candidates = available_assets(paragraph, origin)
            desired_key = str(block.get("source_asset_key") or paragraph_asset_source_key(paragraph, image_position))
            file_hash = file.sha256_hash or ""

            # Original bytes are the safest fallback when a connector cannot expose a native
            # block/image id. The one-to-one claim prevents duplicate images sharing an asset.
            hash_matches = [asset for asset in candidates if file_hash and asset.source_hash == file_hash]
            # Manual edits retain file ids. Prefer them over positions, which shift when
            # an earlier image is removed, including uploads with identical bytes.
            asset = (
                next((item for item in candidates if item.file_id == file.id), None)
                if origin == ContentOrigin.MANUAL
                else None
            )
            if asset is None and len(hash_matches) == 1:
                asset = hash_matches[0]
            if asset is None:
                asset = next((item for item in candidates if item.source_asset_key == desired_key), None)

            if asset is not None:
                claimed_ids.add(asset.id)
                source_key = asset.source_asset_key or unique_source_key(paragraph, desired_key, file_hash)
            else:
                source_key = unique_source_key(paragraph, desired_key, file_hash)
            plans.append((paragraph, block, image_position, file, origin, source_key, asset))

    active_assets = []
    inline_assets = []
    for paragraph, block, image_position, file, origin, source_key, asset in plans:
        if asset is None:
            asset = ParagraphAsset(
                document_id=paragraph.document_id,
                source_asset_key=source_key,
                origin=origin,
            )
        asset.knowledge_id = paragraph.knowledge_id
        asset.paragraph_id = paragraph.id
        asset.file_id = file.id
        asset.position = image_position
        asset.source_hash = file.sha256_hash
        asset.caption = block["caption"]
        asset.sync_state = SyncState.ACTIVE
        asset.visual_strategy_hash = visual_strategy_hash
        if create_with_asset_status is None:
            asset.save()
        else:
            asset.process_status = create_with_asset_status
        claimed_ids.add(asset.id)
        block["asset_id"] = str(asset.id)
        block["source_asset_key"] = asset.source_asset_key
        block["caption"] = asset.caption
        block["ocr_text"] = asset.ocr_text
        block["description"] = asset.description
        active_assets.append(asset)
        if file.source_type in (
            FileSourceType.KNOWLEDGE,
            FileSourceType.DOCUMENT,
            FileSourceType.PARAGRAPH,
            FileSourceType.TEMPORARY_30_MINUTE,
            FileSourceType.TEMPORARY_120_MINUTE,
            FileSourceType.TEMPORARY_1_DAY,
        ):
            inline_assets.append(asset)

    if create_with_asset_status is not None:
        # New documents have no previous assets or recognition results to reconcile.
        for paragraph in paragraphs:
            paragraph.content_schema = schemas[paragraph.id]
        Paragraph.objects.bulk_create(paragraphs, batch_size=1000)
        ParagraphAsset.objects.bulk_create(active_assets, batch_size=1000)
    else:
        ParagraphAsset.objects.filter(
            paragraph_id__in=touched_paragraph_ids,
            origin=ContentOrigin.SYNCED,
        ).exclude(id__in=claimed_ids).update(sync_state=SyncState.REMOTE_DELETED)
        for paragraph in paragraphs:
            paragraph.content_schema = schemas[paragraph.id]
            paragraph.save(update_fields=["content_schema", "update_time"])
    bind_paragraph_image_files(inline_assets)
    return active_assets


@transaction.atomic
def sync_edited_paragraph_assets(paragraph: Paragraph) -> None:
    document = paragraph.document
    strategy = normalize_document_strategy(document.doc_strategy)
    visual_hash = strategy_hashes(strategy)["visual_strategy_hash"]
    previous_assets = {
        str(asset["id"]): asset
        for asset in ParagraphAsset.objects.filter(paragraph_id=paragraph.id).values(
            "id", "file_id", "source_hash", "visual_strategy_hash"
        )
    }
    if document.resource_type == DocumentResourceType.IMAGE:
        # Recognition must not replace text or inline images explicitly edited by the user.
        paragraph.local_state = LocalState.MODIFIED
        paragraph.save(update_fields=["local_state", "update_time"])
    assets = sync_paragraph_assets([paragraph], visual_hash)
    removed_ids = previous_assets.keys() - {str(asset.id) for asset in assets}
    if removed_ids:
        VectorStore.get_embedding_vector().delete_by_source_ids(
            removed_ids, SourceType.IMAGE, paragraph_id=paragraph.id
        )
        # Only unlink assets removed by this edit; the files may still be used elsewhere.
        ParagraphAsset.objects.filter(paragraph_id=paragraph.id, id__in=removed_ids).delete()
    pending_assets = []
    for asset in assets:
        previous = previous_assets.get(str(asset.id))
        file_changed = previous is not None and (
            str(previous["file_id"]) != str(asset.file_id) or previous["source_hash"] != asset.source_hash
        )
        if file_changed:
            asset.ocr_text = ""
            asset.description = ""
            asset.meta = {key: value for key, value in (asset.meta or {}).items() if key != "visual_edited_fields"}
            asset.save(update_fields=["ocr_text", "description", "meta", "update_time"])
        if previous is None or file_changed or previous["visual_strategy_hash"] != visual_hash:
            pending_assets.append(asset)
    defer_visual_assets(pending_assets, strategy)


def process_visual_assets(
    assets: Iterable[ParagraphAsset],
    strategy: Dict | None,
    processor: Optional[Callable[[ParagraphAsset, Dict], Dict]] = None,
    workspace_id: str | None = None,
    *,
    guard_snapshot: bool = False,
) -> None:
    """Run a model/tool adapter. Errors are isolated per image and never abort document import."""
    assets = list(assets)
    normalized = normalize_document_strategy(strategy)
    visual = normalized["visual"]
    visual_hash = strategy_hashes(normalized)["visual_strategy_hash"]
    resolver_error = ""
    if visual["enabled"] and processor is None:
        try:
            processor = resolve_visual_processor(visual, workspace_id or _get_asset_workspace_id(assets))
        except Exception as exc:
            resolver_error = str(exc)[:2000]
    for asset in assets:
        snapshot = (
            {
                field: getattr(asset, field)
                for field in (
                    "file_id",
                    "source_hash",
                    "visual_strategy_hash",
                    "document_id",
                    "paragraph_id",
                    "position",
                )
            }
            if guard_snapshot
            else None
        )
        asset.visual_strategy_hash = visual_hash
        edited_fields = (asset.meta or {}).get("visual_edited_fields", [])
        if not visual["enabled"]:
            asset.process_status = AssetProcessStatus.SKIPPED
            asset.process_error = ""
        elif processor is None:
            asset.process_status = AssetProcessStatus.FAILURE
            asset.process_error = resolver_error or str(_("visual processor adapter is unavailable"))
            if "description" not in edited_fields:
                asset.description = asset.description or asset.caption
        else:
            try:
                output = processor(asset, visual) or {}
                if "caption" not in edited_fields:
                    asset.caption = str(output.get("caption") or asset.caption)
                if "ocr_text" not in edited_fields:
                    asset.ocr_text = str(output.get("ocr_text") or asset.ocr_text)
                if "description" not in edited_fields:
                    asset.description = str(output.get("description") or asset.description or asset.caption)
                output_meta = output.get("meta") if isinstance(output.get("meta"), dict) else {}
                asset.meta = {**(asset.meta or {}), **output_meta}
                asset.process_status = AssetProcessStatus.SUCCESS
                asset.process_error = ""
            except Exception as exc:  # Image failure must not interrupt the remaining document.
                asset.process_status = AssetProcessStatus.FAILURE
                asset.process_error = str(exc)[:2000]
                if "description" not in edited_fields:
                    asset.description = asset.description or asset.caption
        if snapshot is None:
            _save_visual_asset(asset)
        else:
            # A newer sync may replace/move the image or change the strategy while the
            # model runs. Lock only the write-back and discard obsolete results.
            with transaction.atomic():
                # Sync locks paragraphs before assets; use the same order here.
                if (
                    not Paragraph.objects.select_for_update()
                    .filter(id=asset.paragraph_id, document_id=asset.document_id)
                    .exists()
                ):
                    continue
                if (
                    ParagraphAsset.objects.select_for_update()
                    .filter(
                        id=asset.id,
                        process_status=AssetProcessStatus.PENDING,
                        sync_state=SyncState.ACTIVE,
                        **snapshot,
                    )
                    .exists()
                ):
                    _save_visual_asset(asset)


def _save_visual_asset(asset: ParagraphAsset) -> None:
    asset.save(
        update_fields=[
            "caption",
            "ocr_text",
            "description",
            "meta",
            "process_status",
            "process_error",
            "visual_strategy_hash",
            "update_time",
        ]
    )
    _write_asset_description(asset)


def _enqueue_visual_assets(asset_ids: List[str], paragraph_ids: List[str]) -> None:
    from knowledge.tasks import process_paragraph_visual_assets

    try:
        process_paragraph_visual_assets.delay(paragraph_ids)
    except Exception as exc:
        ParagraphAsset.objects.filter(id__in=asset_ids, process_status=AssetProcessStatus.PENDING).update(
            process_status=AssetProcessStatus.FAILURE,
            process_error=str(exc)[:2000],
        )


def defer_visual_assets(assets: Iterable[ParagraphAsset], strategy: Dict | None, *, schedule=False) -> None:
    """Persist pending recognition; an embedding job normally processes it after commit."""
    assets = list(assets)
    if not assets:
        return
    normalized = normalize_document_strategy(strategy)
    if not normalized["visual"]["enabled"]:
        process_visual_assets(assets, normalized)
        return
    visual_hash = strategy_hashes(normalized)["visual_strategy_hash"]
    for asset in assets:
        asset.process_status = AssetProcessStatus.PENDING
        asset.process_error = ""
        asset.visual_strategy_hash = visual_hash
        asset.save(update_fields=["process_status", "process_error", "visual_strategy_hash", "update_time"])
    if schedule:
        transaction.on_commit(
            partial(
                _enqueue_visual_assets,
                [str(asset.id) for asset in assets],
                list(dict.fromkeys(str(asset.paragraph_id) for asset in assets)),
            ),
            robust=True,
        )


@transaction.atomic
def _write_asset_description(asset: ParagraphAsset) -> None:
    paragraph = Paragraph.objects.select_for_update().filter(id=asset.paragraph_id).first()
    if paragraph is None:
        return
    schema = paragraph.content_schema or paragraph_content_schema(paragraph.content)
    images = [block for block in schema if block.get("type") == "image"]
    index = asset.position - 1
    if index < 0 or index >= len(images):
        return
    images[index]["caption"] = asset.caption
    images[index]["ocr_text"] = asset.ocr_text
    images[index]["description"] = asset.description
    paragraph.content_schema = schema
    update_fields = ["content_schema", "update_time"]
    if (
        asset.document.resource_type == DocumentResourceType.IMAGE
        and paragraph.local_state == LocalState.CLEAN
        and asset.process_status == AssetProcessStatus.SUCCESS
    ):
        content = "\n".join(
            value.strip() for value in (asset.caption, asset.ocr_text, asset.description) if value and value.strip()
        )
        if content:
            strategy = normalize_document_strategy(asset.document.doc_strategy)
            paragraph.content = content
            paragraph.chunks = text_to_chunk(content, strategy["split"]["child_length"])
            update_fields.extend(["content", "chunks"])
    elif (
        asset.document.resource_type == DocumentResourceType.DOCUMENT
        and asset.process_status == AssetProcessStatus.SUCCESS
        and asset.document.type in (KnowledgeType.BASE, KnowledgeType.LARK, KnowledgeType.WEB)
        and asset.description.strip()
        and paragraph.local_state != LocalState.DELETED
    ):
        # Use the locked, current Markdown so processing one image cannot undo another
        # image's description or text edited while recognition was running.
        matches = list(IMAGE_PATTERN.finditer(paragraph.content))
        if index < len(matches) and matches[index].group("file_id") == str(asset.file_id):
            match = matches[index]
            description = _description_caption(asset.description)
            start, end = match.span("caption")
            content = paragraph.content[:start] + description + paragraph.content[end:]
            images[index]["raw"] = (
                paragraph.content[match.start() : start] + description + paragraph.content[end : match.end()]
            )
            if content != paragraph.content:
                length_delta = len(content) - len(paragraph.content)
                strategy = normalize_document_strategy(asset.document.doc_strategy)
                paragraph.content = content
                paragraph.chunks = text_to_chunk(content, strategy["split"]["child_length"])
                update_fields.extend(["content", "chunks"])
                Document.objects.filter(id=asset.document_id).update(char_length=F("char_length") + length_delta)
    paragraph.save(update_fields=update_fields)
    if asset.document.resource_type == DocumentResourceType.IMAGE and "content" in update_fields:
        # ZIP imports can restore other paragraphs before and after the image.
        parts = list(
            asset.document.paragraph_set.exclude(local_state=LocalState.DELETED)
            .order_by("position", "id")
            .values("title", "content")
        )
        Document.objects.filter(id=asset.document_id).update(
            char_length=sum(len(part["content"]) for part in parts),
            source_hash=document_source_hash(parts),
        )


def _image_data_url(asset: ParagraphAsset) -> str:
    mime = mimetypes.guess_type(asset.file.file_name)[0] or "application/octet-stream"
    encoded = base64.b64encode(asset.file.get_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _get_asset_workspace_id(assets: List[ParagraphAsset]) -> str | None:
    if not assets:
        return None
    asset = assets[0]
    knowledge = getattr(asset, "knowledge", None)
    return str(knowledge.workspace_id) if knowledge is not None else None


def _get_llm_model(model_id, workspace_id: str | None):
    if not workspace_id:
        raise AppApiException(500, _("Workspace id is required for visual model validation"))
    model = get_model_by_id(model_id, workspace_id)
    if model.model_type != ModelTypeConst.IMAGE.name:
        raise AppApiException(500, _("The selected model is not a vision model"))
    return ModelManage.get_model(model_id, lambda _id: get_model(model))


def resolve_visual_processor(
    visual: Dict, workspace_id: str | None = None
) -> Optional[Callable[[ParagraphAsset, Dict], Dict]]:
    if visual.get("strategy") == "model":
        model = _get_llm_model(visual["model_id"], workspace_id)

        def model_processor(asset: ParagraphAsset, _config: Dict) -> Dict:
            prompt = (
                "请识别图片中的文字并描述图片。只返回 JSON："
                '{"description":"图片描述","ocr_text":"识别文字","caption":"简短标题"}'
            )
            response = model.invoke(
                [
                    HumanMessage(
                        content=[
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": _image_data_url(asset)}},
                        ]
                    )
                ]
            )
            content = response.content if hasattr(response, "content") else response
            if isinstance(content, list):
                content = "".join(
                    str(item.get("text", item)) if isinstance(item, dict) else str(item) for item in content
                )
            text = str(content).strip().removeprefix("```json").removesuffix("```").strip()
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"description": text}

        return model_processor

    if visual.get("strategy") == "tool":
        if not workspace_id:
            raise AppApiException(500, _("Workspace id is required for visual tool validation"))
        authorized_ids = filter_authorized_ids("tool", [str(visual["tool_id"])], workspace_id)
        tool = Tool.objects.filter(id__in=authorized_ids, is_active=True).first()
        if tool is None:
            raise AppApiException(500, _("The selected visual tool does not exist or is not authorized"))

        def tool_processor(asset: ParagraphAsset, _config: Dict) -> Dict:
            data_url = _image_data_url(asset)
            available = {
                "file_id": str(asset.file_id),
                "image": data_url,
                "image_url": data_url,
                "image_base64": data_url.split(",", 1)[1],
            }
            params = {
                field.get("name"): available.get(field.get("name"))
                for field in (tool.input_field_list or [])
                if field.get("name") in available
            }
            init_params = tool.init_params
            if isinstance(init_params, str):
                init_params = json.loads(rsa_long_decrypt(init_params)) if init_params.strip() else {}
            init_defaults = {field["field"]: field.get("default_value") for field in (tool.init_field_list or [])}
            all_params = {**init_defaults, **(init_params or {}), **params}
            output = ToolExecutor().exec_code(tool.code, all_params)
            if isinstance(output, dict):
                return output
            return {"description": str(output)}

        return tool_processor
    return None


def _process_pending_assets(assets: Iterable[ParagraphAsset]) -> None:
    pending_assets = defaultdict(list)
    for asset in assets:
        if asset.process_status == AssetProcessStatus.PENDING:
            pending_assets[asset.document_id].append(asset)
    for document_assets in pending_assets.values():
        first = document_assets[0]
        process_visual_assets(
            document_assets,
            first.document.doc_strategy,
            workspace_id=str(first.knowledge.workspace_id),
            guard_snapshot=True,
        )


def process_pending_visual_assets(paragraph_ids: Iterable[str]) -> None:
    """Complete deferred recognition before querying text for the embedding job."""
    assets = ParagraphAsset.objects.select_related("file", "paragraph", "document", "knowledge").filter(
        paragraph_id__in=paragraph_ids,
        sync_state=SyncState.ACTIVE,
        process_status=AssetProcessStatus.PENDING,
    )
    _process_pending_assets(assets)


def embed_paragraph_assets(paragraph_ids: Iterable[str], embedding_model) -> int:
    """Enhance pending images before indexing captions, descriptions and image units."""
    assets = list(
        ParagraphAsset.objects.select_related("file", "paragraph", "document", "knowledge")
        .filter(paragraph_id__in=paragraph_ids, sync_state=SyncState.ACTIVE)
        .order_by("paragraph_id", "position")
    )
    if not assets:
        return 0
    _process_pending_assets(assets)

    rows = []

    text_units = []
    for asset in assets:
        parts = [
            value.strip() for value in (asset.caption, asset.ocr_text, asset.description) if value and value.strip()
        ]
        if parts:
            text_units.append((asset, "\n".join(parts), "image_description"))
        caption = (asset.caption or "").strip()
        caption_mime_type = mimetypes.guess_type(caption)[0] or ""
        if (
            caption
            and len(set(parts)) > 1
            and caption != asset.file.file_name
            and not caption_mime_type.startswith("image/")
        ):
            # A long visual description can dilute the image's subject for short
            # queries. Keep the caption independently searchable without losing details.
            text_units.append((asset, caption, "image_caption"))

    terms = defaultdict(list)
    for knowledge_id, content in Termbase.objects.filter(
        knowledge_id__in={asset.knowledge_id for asset, _text, _content_type in text_units}
    ).values_list("knowledge_id", "content"):
        terms[knowledge_id].append(content)

    # Captions add another unit per image; use the same bounded batches as paragraph text.
    for batch in sub_array(text_units):
        text_inputs = [text for _, text, _ in batch]
        text_vectors = embedding_model.embed_documents(text_inputs)
        if len(text_vectors) != len(text_inputs):
            raise AppApiException(500, _("The image description embedding model returned an incomplete result"))
        for (asset, text, content_type), vector in zip(batch, text_vectors):
            rows.append(
                Embedding(
                    id=uuid.uuid7(),
                    knowledge_id=asset.knowledge_id,
                    document_id=asset.document_id,
                    paragraph_id=asset.paragraph_id,
                    source_id=str(asset.id),
                    source_type=SourceType.IMAGE,
                    is_active=asset.paragraph.is_active,
                    embedding=[float(item) for item in vector],
                    search_vector=SearchVector(
                        Value(to_ts_vector(text, user_words=terms[asset.knowledge_id])), config="simple"
                    ),
                    meta={
                        "unit_type": "text",
                        "content_type": content_type,
                        "asset_id": str(asset.id),
                        "position": asset.position,
                    },
                )
            )

    if embedding_model.supports_image_embedding():
        image_inputs = [_image_data_url(asset) for asset in assets]
        image_vectors = embedding_model.embed_images(image_inputs)
        if len(image_vectors) != len(image_inputs):
            raise AppApiException(500, _("The image embedding model returned an incomplete result"))
        for asset, vector in zip(assets, image_vectors):
            rows.append(
                Embedding(
                    id=uuid.uuid7(),
                    knowledge_id=asset.knowledge_id,
                    document_id=asset.document_id,
                    paragraph_id=asset.paragraph_id,
                    source_id=str(asset.id),
                    source_type=SourceType.IMAGE,
                    is_active=asset.paragraph.is_active,
                    embedding=[float(item) for item in vector],
                    search_vector="",
                    meta={"unit_type": "image", "asset_id": str(asset.id), "position": asset.position},
                )
            )

    if rows:
        VectorStore.get_embedding_vector().save_embeddings(rows)
    return len(rows)
