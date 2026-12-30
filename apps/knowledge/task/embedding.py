# coding=utf-8

import traceback
from itertools import batched
from typing import List

from celery import current_task
from celery.exceptions import Ignore
from celery_once import AlreadyQueued, QueueOnce
from common.config.embedding_config import ModelManage
from common.event.listener_manage import (
    ListenerManagement,
    UpdateEmbeddingDocumentIdArgs,
    UpdateEmbeddingKnowledgeIdArgs,
    UpdateProblemArgs,
)
from common.exception.app_exception import AppApiException
from common.utils.logger import maxkb_logger
from django.db import transaction
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from models_provider.models import Model
from models_provider.tools import get_model, get_model_default_params
from ops import celery_app

from knowledge.models import Document, Paragraph, State, Status, TaskType
from knowledge.serializers.common import drop_knowledge_index
from knowledge.services.embedding_recovery import EMBEDDING_GENERATION


class DocumentEmbeddingTask(QueueOnce):
    abstract = True

    def apply_async(self, args=None, kwargs=None, **options):
        headers = options.get("headers") or {}
        # A batch of newly inserted documents already has the generation for each committed row.
        if EMBEDDING_GENERATION not in headers:
            document_id = self._get_call_args(args or (), kwargs or {})["document_id"]
            meta = Document.objects.filter(id=document_id).values_list("meta", flat=True).first() or {}
            options["headers"] = {**headers, EMBEDDING_GENERATION: meta.get(EMBEDDING_GENERATION)}
        return super().apply_async(args, kwargs, **options)


def _check_embedding_generation(document_id):
    # A refresh publishes while holding this row lock, so a fast worker waits for its states to commit.
    with transaction.atomic():
        document = Document.objects.select_for_update().filter(id=document_id).first()
        headers = (current_task.request.headers or {}) if current_task else {}
        if document is None or headers.get(EMBEDDING_GENERATION) != document.meta.get(EMBEDDING_GENERATION):
            # Ignore does not call QueueOnce.after_return, which could unlock a newer task.
            raise Ignore()


def get_embedding_model(
    model_id,
    exception_handler=lambda e: maxkb_logger.error(
        _("Failed to obtain vector model: {error} {traceback}").format(error=str(e), traceback=traceback.format_exc())
    ),
):
    try:
        model = QuerySet(Model).filter(id=model_id).first()
        if model is None:
            raise AppApiException(500, _("Model does not exist"))

        default_params = get_model_default_params(model)

        embedding_model = ModelManage.get_model(model_id, lambda _id: get_model(model, **{**default_params}))
    except Exception as e:
        exception_handler(e)
        raise e
    return embedding_model


@celery_app.task(base=QueueOnce, once={"keys": ["paragraph_id"]}, name="celery:embedding_by_paragraph")
def embedding_by_paragraph(paragraph_id, model_id):
    embedding_model = get_embedding_model(model_id)
    ListenerManagement.embedding_by_paragraph(paragraph_id, embedding_model)


@celery_app.task(base=QueueOnce, once={"keys": ["paragraph_id_list"]}, name="celery:embedding_by_paragraph_data_list")
def embedding_by_paragraph_data_list(data_list, paragraph_id_list, model_id):
    embedding_model = get_embedding_model(model_id)
    ListenerManagement.embedding_by_paragraph_data_list(data_list, paragraph_id_list, embedding_model)


@celery_app.task(base=QueueOnce, once={"keys": ["paragraph_id_list"]}, name="celery:embedding_by_paragraph_list")
def embedding_by_paragraph_list(paragraph_id_list, model_id):
    embedding_model = get_embedding_model(model_id)
    ListenerManagement.embedding_by_paragraph_list(paragraph_id_list, embedding_model)


@celery_app.task(base=DocumentEmbeddingTask, once={"keys": ["document_id"]}, name="celery:embedding_by_document")
def embedding_by_document(document_id, model_id, state_list=None):
    """
    向量化文档
    @param state_list:
    @param document_id: 文档id
    @param model_id 向量模型
    :return: None
    """

    _check_embedding_generation(document_id)
    if state_list is None:
        state_list = [
            State.PENDING.value,
            State.STARTED.value,
            State.SUCCESS.value,
            State.FAILURE.value,
            State.REVOKE.value,
            State.REVOKED.value,
            State.IGNORED.value,
        ]

    def exception_handler(e):
        ListenerManagement.update_status(QuerySet(Document).filter(id=document_id), TaskType.EMBEDDING, State.FAILURE)
        maxkb_logger.error(
            _("Failed to obtain vector model: {error} {traceback}").format(
                error=str(e), traceback=traceback.format_exc()
            )
        )

    embedding_model = get_embedding_model(model_id, exception_handler)
    #
    ListenerManagement.embedding_by_document(document_id, embedding_model, state_list)


@transaction.atomic
def _fail_pending_embeddings(documents, failed_generations=None):
    # 首次导入的任务位可能还是 n。重试、取消或已开始的任务不能被旧投递覆盖。
    waiting = f"[{State.PENDING.value}{State.IGNORED.value}]$"
    if failed_generations is not None:
        documents = documents.filter(id__in=failed_generations)
    # Lock by identity first. Filtering on the uncommitted PENDING state would skip a fast
    # delivery failure when the previous version of the document still shows SUCCESS.
    current = documents.select_for_update().order_by("id").values_list("id", "status", f"meta__{EMBEDDING_GENERATION}")
    ids = [
        pk
        for pk, status, generation in current
        if Status(status)[TaskType.EMBEDDING] in (State.PENDING, State.IGNORED)
        and (failed_generations is None or failed_generations[pk] == generation)
    ]
    if not ids:
        return
    affected = Document.objects.filter(id__in=ids)
    paragraphs = Paragraph.objects.filter(document_id__in=ids, status__regex=waiting)
    ListenerManagement.update_status(affected, TaskType.EMBEDDING, State.FAILURE)
    ListenerManagement.update_status(paragraphs, TaskType.EMBEDDING, State.FAILURE)
    ListenerManagement.get_aggregation_document_status_by_query_set(affected)()


def _dispatch_document_embeddings(documents, model_id):
    rows = documents.values_list("id", f"meta__{EMBEDDING_GENERATION}")
    failures = 0
    for batch in batched(rows.iterator(), 500):
        failed = {}
        for document_id, generation in batch:
            try:
                embedding_by_document.apply_async(
                    args=(document_id, model_id), headers={EMBEDDING_GENERATION: generation}
                )
            except AlreadyQueued:
                continue
            except Exception:
                maxkb_logger.exception(f"Failed to queue embedding for document {document_id}")
                failed[document_id] = generation
        if failed:
            _fail_pending_embeddings(documents, failed)
            failures += len(failed)
    if failures:
        raise RuntimeError(f"Failed to queue embedding for {failures} document(s)")


@celery_app.task(name="celery:embedding_by_document_list")
def embedding_by_document_list(document_id_list, model_id):
    _dispatch_document_embeddings(Document.objects.filter(id__in=document_id_list), model_id)


@celery_app.task(base=QueueOnce, once={"keys": ["knowledge_id"]}, name="celery:embedding_by_knowledge")
def embedding_by_knowledge(knowledge_id, model_id):
    """整库刷新先清理旧模型的向量及索引，再按文档投递。"""
    documents = Document.objects.filter(knowledge_id=knowledge_id)
    maxkb_logger.info(_("Start--->Vectorized knowledge: {knowledge_id}").format(knowledge_id=knowledge_id))
    try:
        ListenerManagement.delete_embedding_by_knowledge(knowledge_id)
        drop_knowledge_index(knowledge_id=knowledge_id)
    except Exception:
        maxkb_logger.exception(f"Failed to prepare embedding for knowledge {knowledge_id}")
        _fail_pending_embeddings(documents)
        raise
    _dispatch_document_embeddings(documents, model_id)
    maxkb_logger.info(_("End--->Vectorized knowledge: {knowledge_id}").format(knowledge_id=knowledge_id))


def embedding_by_problem(args, model_id):
    """
    向量话问题
    @param args:    问题对象
    @param model_id: 模型id
    @return:
    """
    embedding_model = get_embedding_model(model_id)
    ListenerManagement.embedding_by_problem(args, embedding_model)


def embedding_by_data_list(args: List, model_id):
    embedding_model = get_embedding_model(model_id)
    ListenerManagement.embedding_by_data_list(args, embedding_model)


@celery_app.task(base=QueueOnce, once={"keys": ["document_id"]}, name="celery:tokenize_by_document")
def tokenize_by_document(document_id, state_list):
    ListenerManagement.tokenize_by_document(document_id, state_list)


@celery_app.task(base=QueueOnce, once={"keys": ["knowledge_id"]}, name="celery:tokenize_by_knowledge")
def tokenize_by_knowledge(knowledge_id):
    """为知识库全部文档提交分词任务，复用文档任务的状态管理和锁。"""
    # 先提交状态更新，再分发文档任务，避免 worker 读到未提交的状态。
    with transaction.atomic():
        ListenerManagement.update_status(
            QuerySet(Document).filter(knowledge_id=knowledge_id), TaskType.TOKENIZE, State.PENDING
        )
        ListenerManagement.update_status(
            QuerySet(Paragraph).filter(knowledge_id=knowledge_id), TaskType.TOKENIZE, State.PENDING
        )
        ListenerManagement.get_aggregation_document_status_by_knowledge_id(knowledge_id)()
    document_ids = QuerySet(Document).filter(knowledge_id=knowledge_id).values_list("id", flat=True)
    state_list = [state.value for state in State]
    for document_id in document_ids.iterator():
        try:
            tokenize_by_document.delay(document_id, state_list)
        except AlreadyQueued:
            continue


def delete_embedding_by_document(document_id):
    """
    删除指定文档id的向量
    @param document_id: 文档id
    @return: None
    """

    ListenerManagement.delete_embedding_by_document(document_id)


def delete_embedding_by_document_list(document_id_list: List[str]):
    """
    删除指定文档列表的向量数据
    @param document_id_list: 文档id列表
    @return: None
    """
    ListenerManagement.delete_embedding_by_document_list(document_id_list)


def delete_embedding_by_knowledge(knowledge_id):
    """
    删除指定数据集向量数据
    @param knowledge_id: 数据集id
    @return: None
    """
    ListenerManagement.delete_embedding_by_knowledge(knowledge_id)


def delete_embedding_by_paragraph(paragraph_id):
    """
    删除指定段落的向量数据
    @param paragraph_id: 段落id
    @return: None
    """
    ListenerManagement.delete_embedding_by_paragraph(paragraph_id)


def delete_embedding_by_source(source_id):
    """
    删除指定资源id的向量数据
    @param source_id: 资源id
    @return: None
    """
    ListenerManagement.delete_embedding_by_source(source_id)


def disable_embedding_by_paragraph(paragraph_id):
    """
    禁用某个段落id的向量
    @param paragraph_id: 段落id
    @return: None
    """
    ListenerManagement.disable_embedding_by_paragraph(paragraph_id)


def enable_embedding_by_paragraph(paragraph_id):
    """
    开启某个段落id的向量数据
    @param paragraph_id: 段落id
    @return: None
    """
    ListenerManagement.enable_embedding_by_paragraph(paragraph_id)


def delete_embedding_by_source_ids(source_ids: List[str]):
    """
    删除向量根据source_id_list
    @param source_ids:
    @return:
    """
    ListenerManagement.delete_embedding_by_source_ids(source_ids)


def update_problem_embedding(problem_id: str, problem_content: str, model_id):
    """
    更新问题
    @param problem_id:
    @param problem_content:
    @param model_id:
    @return:
    """
    model = get_embedding_model(model_id)
    ListenerManagement.update_problem(UpdateProblemArgs(problem_id, problem_content, model))


def update_embedding_knowledge_id(paragraph_id_list, target_knowledge_id):
    """
    修改向量数据到指定知识库
    @param paragraph_id_list: 指定段落的向量数据
    @param target_knowledge_id: 知识库id
    @return:
    """

    ListenerManagement.update_embedding_knowledge_id(
        UpdateEmbeddingKnowledgeIdArgs(paragraph_id_list, target_knowledge_id)
    )


def delete_embedding_by_paragraph_ids(paragraph_ids: List[str]):
    """
    删除指定段落列表的向量数据
    @param paragraph_ids: 段落列表
    @return: None
    """
    ListenerManagement.delete_embedding_by_paragraph_ids(paragraph_ids)


def update_embedding_document_id(
    paragraph_id_list, target_document_id, target_knowledge_id, target_embedding_model_id=None
):
    target_embedding_model = (
        get_embedding_model(target_embedding_model_id) if target_embedding_model_id is not None else None
    )
    ListenerManagement.update_embedding_document_id(
        UpdateEmbeddingDocumentIdArgs(
            paragraph_id_list, target_document_id, target_knowledge_id, target_embedding_model
        )
    )


def delete_embedding_by_knowledge_id_list(knowledge_id_list):
    ListenerManagement.delete_embedding_by_knowledge_id_list(knowledge_id_list)
