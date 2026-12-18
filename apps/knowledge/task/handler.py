# coding=utf-8


import traceback
from urllib.parse import urlsplit, urlunsplit

from common.utils.fork import ChildLink, Fork, remove_fragment
from common.utils.logger import maxkb_logger
from django.db import transaction
from django.db.models import QuerySet
from knowledge.models import State, Status, TaskType
from knowledge.models.knowledge import Document, DocumentResourceType, Knowledge, KnowledgeType
from knowledge.serializers.document import DocumentSerializers
from knowledge.services.document_cleanup import delete_document_data
from knowledge.services.document_name import imported_document_name
from knowledge.services.document_strategy import (
    normalize_document_strategy,
    parse_web_content,
    strategy_hashes,
)
from knowledge.web_assets import internalize_web_images


def normalize_web_url(source_url: str) -> str:
    """Return the URL identity used to match crawl results with stored documents."""
    value = remove_fragment((source_url or "").strip())
    parsed = urlsplit(value)
    path = parsed.path.rstrip("/")
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.query, ""))


def is_web_sync_document(document, source_url: str) -> bool:
    """Limit cleanup to this crawl, with a URL-boundary fallback for legacy documents."""
    meta = document.meta or {}
    root_url = normalize_web_url(source_url)
    if "web_sync_source_url" in meta:
        return bool(meta["web_sync_source_url"]) and normalize_web_url(meta["web_sync_source_url"]) == root_url
    if not meta.get("source_url"):
        return False
    root = urlsplit(root_url)
    page = urlsplit(normalize_web_url(meta["source_url"]))
    prefix = root.path
    if prefix.endswith((".html", ".htm")):
        prefix = prefix.rsplit("/", 1)[0]
    return (root.scheme, root.netloc) == (page.scheme, page.netloc) and (
        page.path == prefix or page.path.startswith(prefix + "/")
    )


def _document_name(child_link: ChildLink) -> str:
    tag_text = getattr(child_link.tag, "text", "") if child_link.tag is not None else ""
    return imported_document_name(tag_text.strip() if tag_text and tag_text.strip() else child_link.url)


def _increment_stats(stats, field, amount=1):
    if stats is not None:
        stats[field] = stats.get(field, 0) + amount


def _page_log_url(url):
    # Sync logs can be shared. Omit credentials, query parameters and fragments.
    page = urlsplit(url)
    return urlunsplit((page.scheme, page.netloc.rsplit("@", 1)[-1], page.path, "", ""))


def _web_documents_by_url(knowledge):
    if knowledge is None:
        return {}
    return {
        normalize_web_url((document.meta or {}).get("source_url", "")): document
        for document in QuerySet(Document).filter(
            knowledge=knowledge,
            type=KnowledgeType.WEB,
            resource_type=DocumentResourceType.DOCUMENT,
        )
        if (document.meta or {}).get("source_url")
    }


def get_save_handler(
    knowledge_id,
    user_id,
    selector,
    doc_strategy=None,
    stats=None,
    source_meta=None,
    prepared_documents=None,
    page_messages=None,
):
    knowledge = QuerySet(Knowledge).filter(id=knowledge_id).first()
    strategy = normalize_document_strategy(
        doc_strategy
        if doc_strategy is not None
        else ((knowledge.meta or {}).get("doc_strategy") if knowledge else None)
    )
    document_by_url = _web_documents_by_url(knowledge)
    source_meta = {
        "web_sync_source_url": normalize_web_url((knowledge.meta or {}).get("source_url", "")) if knowledge else None,
        **(source_meta or {}),
    }

    def handler(child_link: ChildLink, response: Fork.Response):
        if response.status == 200:
            try:
                existing = document_by_url.get(normalize_web_url(child_link.url))
                selected_strategy = (
                    normalize_document_strategy(existing.doc_strategy) if existing is not None else strategy
                )
                document_name = _document_name(child_link)
                content = internalize_web_images(response.content, knowledge_id)
                paragraphs = parse_web_content(content, selected_strategy)
                if existing is not None and not paragraphs:
                    raise ValueError("Remote synchronization returned an empty paragraph snapshot")
                instance = {
                    "name": document_name,
                    "paragraphs": paragraphs,
                    "meta": {**source_meta, "source_url": child_link.url, "selector": selector},
                    "type": KnowledgeType.WEB,
                    "doc_strategy": selected_strategy,
                }
                if prepared_documents is not None:
                    prepared_documents.append(instance)
                    return
                with transaction.atomic():
                    DocumentSerializers.Create(data={"knowledge_id": knowledge_id, "user_id": user_id}).save(
                        instance, with_valid=True, raise_on_enqueue_failure=False
                    )
                _increment_stats(stats, "synced_count")
            except Exception as e:
                _increment_stats(stats, "failed_count")
                if page_messages is not None:
                    page_messages.append(f"Failed to process {_page_log_url(child_link.url)}")
                maxkb_logger.error(f"{str(e)}:{traceback.format_exc()}")
        else:
            missing_child = (
                prepared_documents is not None
                and response.status == 404
                and normalize_web_url(child_link.url) != source_meta["web_sync_source_url"]
            )
            _increment_stats(stats, "skipped_count" if missing_child else "failed_count")
            if page_messages is not None:
                status = f" (HTTP {response.http_status})" if response.http_status is not None else ""
                action = "Skipped" if missing_child else "Failed to fetch"
                page_messages.append(f"{action} {_page_log_url(child_link.url)}{status}")

    return handler


def get_sync_handler(
    knowledge_id,
    user_id,
    doc_strategy=None,
    sync_type="incremental",
    successful_urls=None,
    stats=None,
    sync_source_url=None,
):
    knowledge = QuerySet(Knowledge).filter(id=knowledge_id).first()
    if knowledge is None:
        raise ValueError(f"Knowledge does not exist: {knowledge_id}")
    if sync_type not in {"incremental", "replace"}:
        raise ValueError(f"Unsupported Web knowledge synchronization type: {sync_type}")
    strategy = normalize_document_strategy(
        doc_strategy
        if doc_strategy is not None
        else ((knowledge.meta or {}).get("doc_strategy") if knowledge else None)
    )
    document_by_url = _web_documents_by_url(knowledge)
    sync_source_url = normalize_web_url(
        sync_source_url if sync_source_url is not None else (knowledge.meta or {}).get("source_url", "")
    )

    def handler(child_link: ChildLink, response: Fork.Response):
        if response.status == 200:
            source_url = normalize_web_url(child_link.url)
            if successful_urls is not None:
                successful_urls.add(source_url)
            try:
                document_name = _document_name(child_link)
                existing = document_by_url.get(source_url)
                if existing is not None and sync_type == "incremental":
                    # 存量文档沿用自身策略，知识库策略仅用于新 URL。
                    previous_sync_version = existing.sync_version
                    DocumentSerializers.Sync(
                        data={
                            "knowledge_id": knowledge.id,
                            "document_id": existing.id,
                            "strategy_mode": "default",
                        }
                    ).sync(response=response)
                    if stats is not None:
                        refreshed = QuerySet(Document).filter(id=existing.id).first()
                        sync_state = Status.of(refreshed.status)[TaskType.SYNC] if refreshed is not None else None
                        if sync_state == State.FAILURE:
                            _increment_stats(stats, "failed_count")
                        elif refreshed.sync_version == previous_sync_version:
                            _increment_stats(stats, "skipped_count")
                        else:
                            _increment_stats(stats, "synced_count")
                    return

                selected_selector = (
                    (existing.meta or {}).get("selector")
                    if existing is not None
                    else (knowledge.meta or {}).get("selector")
                )
                selected_strategy = (
                    normalize_document_strategy(existing.doc_strategy) if existing is not None else strategy
                )
                content = internalize_web_images(response.content, knowledge.id)
                paragraphs = parse_web_content(content, selected_strategy)
                if existing is not None and not paragraphs:
                    raise ValueError("Remote synchronization returned an empty paragraph snapshot")
                deleted_ids = []
                with transaction.atomic():
                    created = DocumentSerializers.Create(data={"knowledge_id": knowledge.id, "user_id": user_id}).save(
                        {
                            "name": document_name,
                            "paragraphs": paragraphs,
                            "meta": {
                                "source_url": source_url,
                                "selector": selected_selector,
                                "web_sync_source_url": sync_source_url,
                            },
                            "type": KnowledgeType.WEB,
                            "doc_strategy": selected_strategy,
                        },
                        with_valid=True,
                        raise_on_enqueue_failure=False,
                    )
                    if existing is not None:
                        deleted_ids = delete_document_data([existing.id], knowledge_id=knowledge.id)
                _increment_stats(stats, "deleted_count", len(deleted_ids))
                created_id = created.get("id") if isinstance(created, dict) else None
                if created_id:
                    document_by_url[source_url] = QuerySet(Document).filter(id=created_id).first()
                _increment_stats(stats, "synced_count")
            except Exception as e:
                _increment_stats(stats, "failed_count")
                maxkb_logger.error(f"{str(e)}:{traceback.format_exc()}")
        else:
            _increment_stats(stats, "failed_count")

    return handler


def get_sync_web_document_handler(knowledge_id, user_id, doc_strategy=None):
    strategy = normalize_document_strategy(doc_strategy)

    def handler(source_url: str, selector, response: Fork.Response):
        if response.status == 200:
            try:
                content = internalize_web_images(response.content, knowledge_id)
                paragraphs = parse_web_content(content, strategy)
                # 插入
                DocumentSerializers.Create(data={"knowledge_id": knowledge_id, "user_id": user_id}).save(
                    {
                        "name": imported_document_name(source_url),
                        "paragraphs": paragraphs,
                        "meta": {"source_url": source_url, "selector": selector, "web_sync_source_url": None},
                        "type": KnowledgeType.WEB,
                        "doc_strategy": strategy,
                    },
                    with_valid=True,
                )
            except Exception as e:
                maxkb_logger.error(f"{str(e)}:{traceback.format_exc()}")
        else:
            hashes = strategy_hashes(strategy)
            Document(
                name=imported_document_name(source_url),
                knowledge_id=knowledge_id,
                meta={
                    "source_url": source_url,
                    "selector": selector,
                    "allow_download": True,
                    "web_sync_source_url": None,
                },
                type=KnowledgeType.WEB,
                char_length=0,
                status=State.FAILURE,
                user_id=user_id,
                doc_strategy=strategy,
                **hashes,
            ).save()

    return handler
