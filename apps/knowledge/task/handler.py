# coding=utf-8


import re
import traceback

from common.utils.fork import ChildLink, Fork
from common.utils.logger import maxkb_logger
from common.utils.split_model import get_split_model
from django.db import transaction
from django.db.models import QuerySet

from knowledge.models import Paragraph, ProblemParagraphMapping, State
from knowledge.models.knowledge import Document, Knowledge, KnowledgeType


def get_save_handler(knowledge_id, user_id, selector):
    from knowledge.serializers.document import DocumentSerializers

    def handler(child_link: ChildLink, response: Fork.Response):
        if response.status == 200:
            try:
                document_name = (
                    child_link.tag.text
                    if child_link.tag is not None and len(child_link.tag.text.strip()) > 0
                    else child_link.url
                )
                paragraphs = get_split_model("web.md").parse(response.content)
                DocumentSerializers.Create(data={"knowledge_id": knowledge_id, "user_id": user_id}).save(
                    {
                        "name": document_name,
                        "paragraphs": paragraphs,
                        "meta": {"source_url": child_link.url, "selector": selector},
                        "type": KnowledgeType.WEB,
                    },
                    with_valid=True,
                )
            except Exception as e:
                maxkb_logger.error(f"{str(e)}:{traceback.format_exc()}")

    return handler


def get_sync_handler(knowledge_id, user_id):
    from knowledge.serializers.document import DocumentSerializers

    knowledge = QuerySet(Knowledge).filter(id=knowledge_id).first()

    def handler(child_link: ChildLink, response: Fork.Response):
        if response.status == 200:
            try:
                document_name = (
                    child_link.tag.text
                    if child_link.tag is not None and len(child_link.tag.text.strip()) > 0
                    else child_link.url
                )
                paragraphs = get_split_model("web.md").parse(response.content)
                first = QuerySet(Document).filter(meta__source_url=child_link.url.strip(), knowledge=knowledge).first()
                if first is not None:
                    # 如果存在,使用文档同步
                    DocumentSerializers.Sync(data={"document_id": first.id}).sync()
                else:
                    # 插入
                    DocumentSerializers.Create(data={"knowledge_id": knowledge.id, "user_id": user_id}).save(
                        {
                            "name": document_name,
                            "paragraphs": paragraphs,
                            "meta": {"source_url": child_link.url.strip(), "selector": knowledge.meta.get("selector")},
                            "type": KnowledgeType.WEB,
                        },
                        with_valid=True,
                    )
            except Exception as e:
                maxkb_logger.error(f"{str(e)}:{traceback.format_exc()}")

    return handler


def get_sync_web_document_handler(knowledge_id, user_id):
    from knowledge.serializers.document import DocumentSerializers

    def handler(source_url: str, selector, response: Fork.Response):
        if response.status == 200:
            try:
                paragraphs = get_split_model("web.md").parse(response.content)
                # 插入
                DocumentSerializers.Create(data={"knowledge_id": knowledge_id, "user_id": user_id}).save(
                    {
                        "name": source_url[0:128],
                        "paragraphs": paragraphs,
                        "meta": {"source_url": source_url, "selector": selector},
                        "type": KnowledgeType.WEB,
                    },
                    with_valid=True,
                )
            except Exception as e:
                maxkb_logger.error(f"{str(e)}:{traceback.format_exc()}")
        else:
            Document(
                name=source_url[0:128],
                knowledge_id=knowledge_id,
                meta={"source_url": source_url, "selector": selector, "allow_download": True},
                type=KnowledgeType.WEB,
                char_length=0,
                status=State.FAILURE,
            ).save()

    return handler


@transaction.atomic
def save_generated_problems(paragraph, text):
    from knowledge.serializers.paragraph import ParagraphSerializers

    matches = re.findall(r"<question>(.*?)</question>", text, flags=re.DOTALL)
    questions = dict.fromkeys(match.strip() for match in matches if match.strip())
    if not questions:
        raise ValueError("Model response contains no non-empty <question> tags")

    scope = {"knowledge_id": paragraph.knowledge_id, "document_id": paragraph.document_id}
    # Serialize retries for the same paragraph before checking its existing links.
    paragraph = Paragraph.objects.select_for_update().get(id=paragraph.id, **scope)
    existing = set(ProblemParagraphMapping.objects.filter(
        paragraph_id=paragraph.id, **scope, problem__content__in=questions,
    ).values_list("problem__content", flat=True))
    knowledge = paragraph.knowledge
    serializer = ParagraphSerializers.Problem(data={
        **scope, "paragraph_id": paragraph.id, "workspace_id": knowledge.workspace_id,
    })
    for question in questions:
        if question not in existing:
            serializer.save(instance={"content": question}, with_embedding=knowledge.embedding_model_id is not None)
