"""Shared REST/MCP retrieval using the existing vector search and recall statistics."""

import math

from django.utils.translation import gettext as _
from rest_framework.exceptions import ValidationError

from common.config.embedding_config import VectorStore
from common.utils.thread_pool import release_connection_before_wait
from knowledge.models import (
    Document,
    File,
    FileSourceType,
    LocalState,
    Paragraph,
    ParagraphAsset,
    ProblemParagraphMapping,
    SearchMode,
    SourceType,
)
from knowledge.serializers.common import get_embedding_model_by_knowledge_id
from knowledge.serializers.external_retrieval import RetrievalRequest
from knowledge.services.multimodal_retrieval import (
    QueryImageError,
    get_retrieval_source_metadata,
    load_image_query_inputs,
)
from knowledge.services.retrieval_access import authorize_external, refresh_identity
from knowledge.services.retrieval_stats import record_recall_safely


def _source_links(matches, paragraphs, knowledge_id):
    """按类型批量读取来源，保留来源与文档、段落的完整对应关系。"""
    links = set()
    for kind, model in ((SourceType.PROBLEM, ProblemParagraphMapping), (SourceType.IMAGE, ParagraphAsset)):
        source_type = str(kind.value)
        source_ids = {
            hit["source_id"]
            for hit in matches
            if str(hit.get("source_type")) == source_type
            and hit.get("source_id")
            and str(hit["paragraph_id"]) in paragraphs
        }
        if not source_ids:
            continue
        rows = model.objects.filter(knowledge_id=knowledge_id, id__in=source_ids).values_list(
            "id", "paragraph_id", "document_id"
        )
        for source_id, paragraph_id, document_id in rows:
            links.add((source_type, str(source_id), paragraph_id, document_id))
    return links


def valid_source(hit, paragraph, links):
    source_id, source_type = str(hit.get("source_id")), str(hit.get("source_type"))
    if source_type in {str(SourceType.PARAGRAPH.value), str(SourceType.TITLE.value)}:
        return source_id == str(paragraph.id)
    return (source_type, source_id, paragraph.id, paragraph.document_id) in links


def score(value):
    value = float(value or 0)
    return value if math.isfinite(value) else 0.0


def retrieve(knowledge_id, identity, data):
    request = RetrievalRequest(data=data)
    request.is_valid(raise_exception=True)
    data = request.validated_data
    knowledge = authorize_external(knowledge_id, refresh_identity(identity))
    excluded = list(Document.objects.filter(knowledge_id=knowledge.id, is_active=False).values_list("id", flat=True))
    mode = SearchMode(data["search_mode"])
    model = get_embedding_model_by_knowledge_id(knowledge.id) if mode != SearchMode.keywords else None
    image_inputs = []
    if data["image_list"]:
        if not model.supports_image_embedding():
            raise ValidationError({"image_list": _("The current embedding model does not support image embedding")})
        uploads = File.objects.filter(source_type=FileSourceType.CHAT, meta__user_id=identity.user_id)
        try:
            image_inputs = load_image_query_inputs(data["image_list"], file_queryset=uploads)
        except QueryImageError as exc:
            raise ValidationError({"image_list": str(exc.message)}) from exc
    if mode != SearchMode.keywords:
        # 向量和混合检索会先请求嵌入模型，关键词检索直接使用数据库。
        release_connection_before_wait()
    matches = VectorStore.get_embedding_vector().hit_test(
        data["query_text"],
        [str(knowledge.id)],
        list(map(str, excluded)),
        data["top_number"],
        data["similarity"],
        mode,
        model,
        image_list=image_inputs,
    )
    # Check current credentials and publication again after the potentially slow model call.
    knowledge = authorize_external(knowledge_id, refresh_identity(identity))
    paragraphs = {
        str(p.id): p
        for p in Paragraph.objects.select_related("document")
        .only("id", "title", "content", "document__name", "document__resource_type", "document__meta")
        .exclude(local_state=LocalState.DELETED)
        .filter(
            id__in=[row["paragraph_id"] for row in matches],
            knowledge_id=knowledge.id,
            document__knowledge_id=knowledge.id,
            is_active=True,
            document__is_active=True,
        )
    }
    links = _source_links(matches, paragraphs, knowledge.id)
    hits, recalled, seen = [], [], set()
    for match in matches:
        paragraph = paragraphs.get(str(match["paragraph_id"]))
        if paragraph is None or paragraph.id in seen or not valid_source(match, paragraph, links):
            continue
        seen.add(paragraph.id)
        hits.append(
            {
                **get_retrieval_source_metadata(
                    knowledge.type,
                    paragraph.document.resource_type,
                    (paragraph.document.meta or {}).get("source_file_id"),
                ),
                "paragraph_id": str(paragraph.id),
                "document_id": str(paragraph.document_id),
                "title": paragraph.title,
                "content": paragraph.content[:8000],
                "similarity": score(match.get("similarity")),
                "comprehensive_score": score(match.get("comprehensive_score")),
                "source_type": match.get("source_type"),
                "source_id": str(match.get("source_id")),
                "citation": {
                    "knowledge_id": str(knowledge.id),
                    "knowledge_name": knowledge.name,
                    "document_id": str(paragraph.document_id),
                    "document_name": paragraph.document.name,
                    "paragraph_id": str(paragraph.id),
                },
            }
        )
        recalled.append(match)
    authorize_external(knowledge_id, refresh_identity(identity))
    record_recall_safely(recalled)
    return {"knowledge_id": str(knowledge.id), "hits": hits}
