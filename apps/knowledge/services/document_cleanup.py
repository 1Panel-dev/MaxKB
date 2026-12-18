"""Shared cleanup operations for document replacement and deletion."""

from collections import defaultdict
from collections.abc import Iterable

from django.db import transaction
from django.db.models import QuerySet

from knowledge.models import (
    ContentOrigin,
    Document,
    DocumentTag,
    File,
    FileSourceType,
    Paragraph,
    Problem,
    ProblemParagraphMapping,
)
from knowledge.services.file_cleanup import paragraph_file_owners
from knowledge.task.embedding import delete_embedding_by_document_list, delete_embedding_by_paragraph_ids


def _delete_problems_and_mappings(paragraph_ids: list[str]) -> None:
    mappings = QuerySet(ProblemParagraphMapping).filter(paragraph_id__in=paragraph_ids)
    problem_ids = set(mappings.values_list("problem_id", flat=True))
    mappings.delete()
    if not problem_ids:
        return
    remaining_problem_ids = set(
        QuerySet(ProblemParagraphMapping).filter(problem_id__in=problem_ids).values_list("problem_id", flat=True)
    )
    QuerySet(Problem).filter(id__in=problem_ids - remaining_problem_ids).delete()


def release_document_files(document_ids: list[str], *, knowledge_id, file_id=None) -> None:
    """Release files of locked documents, preserving other references in the same knowledge base."""
    # Legacy metadata may point at another resource. Only the owning document
    # can release or transfer a file.
    owned = QuerySet(File).filter(source_id__in=document_ids, source_type=FileSourceType.DOCUMENT)
    if file_id is not None:
        owned = owned.filter(id=file_id)
    files = list(owned.select_for_update().order_by("id"))
    if not files:
        return
    file_ids = [str(file.id) for file in files]
    remaining_owners = {}
    for file_id, document_id in (
        QuerySet(Document)
        .exclude(id__in=document_ids)
        .filter(knowledge_id=knowledge_id, meta__source_file_id__in=file_ids)
        .order_by("id")
        .values_list("meta__source_file_id", "id")
    ):
        remaining_owners.setdefault(file_id, (FileSourceType.DOCUMENT, str(document_id)))
    for file_id, paragraph_id in (
        paragraph_file_owners(knowledge_id)
        .filter(file_id__in=file_ids)
        .order_by("paragraph_id")
        .values_list("file_id", "paragraph_id")
    ):
        remaining_owners.setdefault(str(file_id), (FileSourceType.PARAGRAPH, str(paragraph_id)))

    deleting_ids = []
    for file in files:
        owner = remaining_owners.get(str(file.id))
        if owner:
            QuerySet(File).filter(id=file.id).update(source_type=owner[0], source_id=owner[1])
        else:
            deleting_ids.append(file.id)
    QuerySet(File).filter(id__in=deleting_ids).delete()


def delete_synced_paragraph_data(document_id, paragraph_ids: Iterable[str]) -> list[str]:
    """Delete missing source paragraphs inside the caller's document-sync transaction.

    Asset rows cascade with paragraphs. Paragraph deletion transfers shared image
    ownership to remaining references; callers stage any incoming image reuse first.
    """
    paragraphs = QuerySet(Paragraph).filter(
        document_id=document_id, id__in=list(paragraph_ids), origin=ContentOrigin.SYNCED
    )
    existing_ids = [str(paragraph_id) for paragraph_id in paragraphs.values_list("id", flat=True)]
    if not existing_ids:
        return []
    _delete_problems_and_mappings(existing_ids)
    delete_embedding_by_paragraph_ids(existing_ids)
    paragraphs.delete()
    return existing_ids


@transaction.atomic
def reset_document_content(document_ids: Iterable[str]) -> list[str]:
    """Remove generated content while retaining document identity and external-source metadata."""
    normalized_ids = [str(document_id) for document_id in document_ids]
    if not normalized_ids:
        return []
    existing_ids = [
        str(document_id)
        for document_id in QuerySet(Document).filter(id__in=normalized_ids).values_list("id", flat=True)
    ]
    if not existing_ids:
        return []
    paragraph_ids = list(QuerySet(Paragraph).filter(document_id__in=existing_ids).values_list("id", flat=True))
    _delete_problems_and_mappings(paragraph_ids)
    QuerySet(Paragraph).filter(id__in=paragraph_ids).delete()
    delete_embedding_by_document_list(existing_ids)
    QuerySet(Document).filter(id__in=existing_ids).update(char_length=0, source_hash="")
    return existing_ids


@transaction.atomic
def delete_document_data(document_ids: Iterable[str], *, knowledge_id=None) -> list[str]:
    """Delete documents and every relation managed by the regular document API."""
    normalized_ids = [str(document_id) for document_id in document_ids]
    if not normalized_ids:
        return []

    documents = QuerySet(Document).select_for_update().filter(id__in=normalized_ids).order_by("id")
    if knowledge_id is not None:
        documents = documents.filter(knowledge_id=knowledge_id)
    existing_ids = []
    documents_by_knowledge = defaultdict(list)
    for document_id, owner_id in documents.values_list("id", "knowledge_id"):
        existing_ids.append(str(document_id))
        documents_by_knowledge[owner_id].append(str(document_id))
    if not existing_ids:
        return []

    paragraph_ids = list(QuerySet(Paragraph).filter(document_id__in=existing_ids).values_list("id", flat=True))
    _delete_problems_and_mappings(paragraph_ids)
    QuerySet(Paragraph).filter(id__in=paragraph_ids).delete()
    for owner_id, owned_ids in documents_by_knowledge.items():
        release_document_files(owned_ids, knowledge_id=owner_id)
    delete_embedding_by_document_list(existing_ids)
    QuerySet(DocumentTag).filter(document_id__in=existing_ids).delete()
    QuerySet(Document).filter(id__in=existing_ids).delete()
    return existing_ids
