"""Problem association services shared by generation tasks."""

import re

import uuid_utils.compat as uuid
from django.db import transaction
from django.db.models import QuerySet

from knowledge.models import Knowledge, Paragraph, Problem, ProblemParagraphMapping, SourceType
from knowledge.task.embedding import embedding_by_problem


@transaction.atomic
def save_problem(knowledge_id, document_id, paragraph_id, generated_text) -> bool:
    """Return whether this line contains a question linked to the requested paragraph."""
    generated_text = re.sub(r"^\d+\.\s*", "", generated_text)
    match = re.search(r"<question>(.*?)</question>", generated_text, flags=re.DOTALL)
    content = match.group(1) if match else None
    if not content or not content.strip():
        return False

    paragraph_exists = (
        QuerySet(Paragraph)
        .filter(
            id=paragraph_id,
            document_id=document_id,
            knowledge_id=knowledge_id,
        )
        .exists()
    )
    if not paragraph_exists:
        return False

    problem = QuerySet(Problem).filter(knowledge_id=knowledge_id, content=content).first()
    if problem is None:
        problem = Problem(id=uuid.uuid7(), knowledge_id=knowledge_id, content=content)
        problem.save()

    mapping = (
        QuerySet(ProblemParagraphMapping)
        .filter(
            knowledge_id=knowledge_id,
            problem_id=problem.id,
            paragraph_id=paragraph_id,
        )
        .first()
    )
    if mapping is not None:
        return True

    mapping = ProblemParagraphMapping(
        id=uuid.uuid7(),
        problem_id=problem.id,
        document_id=document_id,
        paragraph_id=paragraph_id,
        knowledge_id=knowledge_id,
    )
    mapping.save()
    knowledge = QuerySet(Knowledge).filter(id=knowledge_id).first()
    if knowledge is None or knowledge.embedding_model_id is None:
        return True
    embedding_by_problem(
        {
            "text": problem.content,
            "is_active": True,
            "source_type": SourceType.PROBLEM,
            "source_id": mapping.id,
            "document_id": document_id,
            "paragraph_id": paragraph_id,
            "knowledge_id": knowledge_id,
        },
        str(knowledge.embedding_model_id),
    )
    return True
