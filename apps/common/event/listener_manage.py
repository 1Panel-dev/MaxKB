# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： listener_manage.py
@date：2023/10/20 14:01
@desc:
"""

import os
import threading
import traceback
from collections import defaultdict
from typing import List

import django.db.models
from django.db.models import QuerySet, Value
from django.db.models.functions import Coalesce, NullIf, Reverse, Substr
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from knowledge.models import (
    Document,
    Embedding,
    Paragraph,
    ParagraphAsset,
    ProblemParagraphMapping,
    SearchMode,
    SourceType,
    State,
    Status,
    TaskType,
    Termbase,
)
from knowledge.serializers.common import create_knowledge_index
from knowledge.services.paragraph_assets import embed_paragraph_assets, process_pending_visual_assets
from knowledge.vector.base_vector import build_search_vector, chunk_data_list, normalize_for_embedding
from maxkb.conf import PROJECT_DIR
from models_provider.base_model_provider import MaxKBBaseEmbeddingModel

from common.config.embedding_config import VectorStore
from common.db.search import get_dynamics_model, native_search, native_update
from common.utils.common import get_file_content
from common.utils.lock import RedisLock
from common.utils.logger import maxkb_logger
from common.utils.page_utils import page_desc

lock = threading.Lock()


class SyncWebKnowledgeArgs:
    def __init__(self, lock_key: str, url: str, selector: str, handler):
        self.lock_key = lock_key
        self.url = url
        self.selector = selector
        self.handler = handler


class SyncWebDocumentArgs:
    def __init__(self, source_url_list: List[str], selector: str, handler):
        self.source_url_list = source_url_list
        self.selector = selector
        self.handler = handler


class UpdateProblemArgs:
    def __init__(self, problem_id: str, problem_content: str, embedding_model: MaxKBBaseEmbeddingModel):
        self.problem_id = problem_id
        self.problem_content = problem_content
        self.embedding_model = embedding_model


class UpdateEmbeddingKnowledgeIdArgs:
    def __init__(self, paragraph_id_list: List[str], target_knowledge_id: str):
        self.paragraph_id_list = paragraph_id_list
        self.target_knowledge_id = target_knowledge_id


class UpdateEmbeddingDocumentIdArgs:
    def __init__(
        self,
        paragraph_id_list: List[str],
        target_document_id: str,
        target_knowledge_id: str,
        target_embedding_model: MaxKBBaseEmbeddingModel = None,
    ):
        self.paragraph_id_list = paragraph_id_list
        self.target_document_id = target_document_id
        self.target_knowledge_id = target_knowledge_id
        self.target_embedding_model = target_embedding_model


class ListenerManagement:
    @staticmethod
    def embedding_by_problem(args, embedding_model: MaxKBBaseEmbeddingModel):
        VectorStore.get_embedding_vector().save(**args, embedding=embedding_model)

    @staticmethod
    def embedding_by_paragraph_list(paragraph_id_list, embedding_model: MaxKBBaseEmbeddingModel):
        try:
            process_pending_visual_assets(paragraph_id_list)
            data_list = native_search(
                {
                    "problem": QuerySet(get_dynamics_model({"paragraph.id": django.db.models.CharField()})).filter(
                        **{"paragraph.id__in": paragraph_id_list}
                    ),
                    "paragraph": QuerySet(Paragraph).filter(id__in=paragraph_id_list),
                },
                select_string=get_file_content(
                    os.path.join(PROJECT_DIR, "apps", "common", "sql", "list_embedding_text.sql")
                ),
            )
            ListenerManagement.embedding_by_paragraph_data_list(
                data_list, paragraph_id_list=paragraph_id_list, embedding_model=embedding_model
            )
        except Exception as e:
            maxkb_logger.error(
                _("Query vector data: {paragraph_id_list} error {error} {traceback}").format(
                    paragraph_id_list=paragraph_id_list, error=str(e), traceback=traceback.format_exc()
                )
            )

    @staticmethod
    def embedding_by_paragraph_data_list(data_list, paragraph_id_list, embedding_model: MaxKBBaseEmbeddingModel):
        maxkb_logger.info(
            _("Start--->Embedding paragraph: {paragraph_id_list}").format(paragraph_id_list=paragraph_id_list)
        )
        try:
            # 删除段落
            VectorStore.get_embedding_vector().delete_by_paragraph_ids(paragraph_id_list)

            def is_save_function():
                return QuerySet(Paragraph).filter(id__in=paragraph_id_list).exists()

            # 批量向量化
            VectorStore.get_embedding_vector().batch_save(data_list, embedding_model, is_save_function)
            embed_paragraph_assets(paragraph_id_list, embedding_model)
            ListenerManagement.update_status(
                QuerySet(Paragraph).filter(id__in=paragraph_id_list), TaskType.EMBEDDING, State.SUCCESS
            )
        except Exception as e:
            maxkb_logger.error(
                _("Vectorized paragraph: {paragraph_id_list} error {error} {traceback}").format(
                    paragraph_id_list=paragraph_id_list, error=str(e), traceback=traceback.format_exc()
                )
            )
            ListenerManagement.update_status(
                QuerySet(Paragraph).filter(id__in=paragraph_id_list), TaskType.EMBEDDING, State.FAILURE
            )
        finally:
            maxkb_logger.info(
                _("End--->Embedding paragraph: {paragraph_id_list}").format(paragraph_id_list=paragraph_id_list)
            )

    @staticmethod
    def embedding_by_paragraph(paragraph_id, embedding_model: MaxKBBaseEmbeddingModel):
        """
        向量化段落 根据段落id
        @param paragraph_id:    段落id
        @param embedding_model:  向量模型
        """
        maxkb_logger.info(_("Start--->Embedding paragraph: {paragraph_id}").format(paragraph_id=paragraph_id))
        # 更新到开始状态
        ListenerManagement.update_status(QuerySet(Paragraph).filter(id=paragraph_id), TaskType.EMBEDDING, State.STARTED)
        try:
            process_pending_visual_assets([paragraph_id])
            data_list = ListenerManagement._list_embedding_text(paragraph_id)
            # 删除段落
            VectorStore.get_embedding_vector().delete_by_paragraph_id(paragraph_id)

            def is_the_task_interrupted():
                _paragraph = QuerySet(Paragraph).filter(id=paragraph_id).first()
                if _paragraph is None or Status(_paragraph.status)[TaskType.EMBEDDING] == State.REVOKE:
                    return True
                return False

            # 批量向量化
            VectorStore.get_embedding_vector().batch_save(data_list, embedding_model, is_the_task_interrupted)
            embed_paragraph_assets([paragraph_id], embedding_model)
            # 更新到开始状态
            ListenerManagement.update_status(
                QuerySet(Paragraph).filter(id=paragraph_id), TaskType.EMBEDDING, State.SUCCESS
            )
        except Exception as e:
            maxkb_logger.error(
                _("Vectorized paragraph: {paragraph_id} error {error} {traceback}").format(
                    paragraph_id=paragraph_id, error=str(e), traceback=traceback.format_exc()
                )
            )
            ListenerManagement.update_status(
                QuerySet(Paragraph).filter(id=paragraph_id), TaskType.EMBEDDING, State.FAILURE
            )
        finally:
            maxkb_logger.info(_("End--->Embedding paragraph: {paragraph_id}").format(paragraph_id=paragraph_id))

    @staticmethod
    def embedding_by_data_list(data_list: List, embedding_model: MaxKBBaseEmbeddingModel):
        # 批量向量化
        VectorStore.get_embedding_vector().batch_save(data_list, embedding_model, lambda: False)

    @staticmethod
    def get_embedding_paragraph_apply(embedding_model, is_the_task_interrupted, post_apply=lambda: None):
        def embedding_paragraph_apply(paragraph_list):
            for paragraph in paragraph_list:
                if is_the_task_interrupted():
                    break
                ListenerManagement.embedding_by_paragraph(str(paragraph.get("id")), embedding_model)
            post_apply()

        return embedding_paragraph_apply

    @staticmethod
    def _list_embedding_text(paragraph_id):
        return native_search(
            {
                "problem": QuerySet(get_dynamics_model({"paragraph.id": django.db.models.CharField()})).filter(
                    **{"paragraph.id": paragraph_id}
                ),
                "paragraph": QuerySet(Paragraph).filter(id=paragraph_id),
            },
            select_string=get_file_content(
                os.path.join(PROJECT_DIR, "apps", "common", "sql", "list_embedding_text.sql")
            ),
        )

    @staticmethod
    def _get_tokenize_texts(paragraph_id, embedding_list):
        """
        还原每条向量数据入库时的文本，返回与 embedding_list 顺序一致的 (文本, 标题)，不需要分词的返回 None
        同一段落下有正文块、关联问题和图片三类数据，正文块按入库顺序（id 有序）与切块结果对应
        """
        texts = defaultdict(list)
        # 与向量化使用相同的查询和切块方式
        for item in chunk_data_list(ListenerManagement._list_embedding_text(paragraph_id)):
            texts[(int(item["source_type"]), str(item["source_id"]))].append(
                (normalize_for_embedding(item["text"]), item["title"])
            )
        assets = {str(asset.id): asset for asset in QuerySet(ParagraphAsset).filter(paragraph_id=paragraph_id)}

        rows, result = defaultdict(list), {}
        for data in embedding_list:
            if int(data.source_type) != SourceType.IMAGE:
                rows[(int(data.source_type), str(data.source_id))].append(data)
                continue
            asset = assets.get(str(data.source_id))
            content_type = data.meta.get("content_type")
            if data.meta.get("unit_type") != "text" or asset is None:
                # 图片向量没有文本
                result[data.id] = None
            elif content_type == "image_caption":
                result[data.id] = ((asset.caption or "").strip(), None)
            else:
                parts = [asset.caption, asset.ocr_text, asset.description]
                text = "\n".join(part.strip() for part in parts if part and part.strip())
                result[data.id] = (text, None)
        for key, data_list in rows.items():
            if len(data_list) != len(texts[key]):
                # 向量化之后内容或切块方式已变化，无法对应时不写入，避免内容错位
                raise ValueError(
                    f"The text of {key} has changed since it was vectorized "
                    f"({len(data_list)} rows, {len(texts[key])} chunks), please vectorize the paragraph again"
                )
            result.update({data.id: text for data, text in zip(data_list, texts[key])})
        return [result[data.id] for data in embedding_list]

    @staticmethod
    def tokenize_by_paragraph(paragraph_id):
        maxkb_logger.info(_("Start--->Tokenize paragraph: {paragraph_id}").format(paragraph_id=paragraph_id))
        # 更新到开始状态
        ListenerManagement.update_status(QuerySet(Paragraph).filter(id=paragraph_id), TaskType.TOKENIZE, State.STARTED)
        try:
            paragraph = QuerySet(Paragraph).filter(id=paragraph_id).first()
            if paragraph is None:
                return
            # 提前查询一次用户词汇，避免循环内重复查询
            user_words = list(
                QuerySet(Termbase).filter(knowledge_id=paragraph.knowledge_id).values_list("content", flat=True)
            )
            embedding_list = list(QuerySet(Embedding).filter(paragraph_id=paragraph_id).order_by("id"))
            data_list = []
            for data, item in zip(
                embedding_list, ListenerManagement._get_tokenize_texts(paragraph_id, embedding_list), strict=True
            ):
                if item is None:
                    continue
                text, title = item
                data.search_vector = build_search_vector(text, user_words, title)
                data_list.append(data)
            # 批量保存，减少数据库写入次数
            QuerySet(Embedding).filter(paragraph_id=paragraph_id).bulk_update(data_list, ["search_vector"])

            ListenerManagement.update_status(
                QuerySet(Paragraph).filter(id=paragraph_id), TaskType.TOKENIZE, State.SUCCESS
            )
        except Exception as e:
            maxkb_logger.error(
                _("Tokenize paragraph: {paragraph_id} error {error} {traceback}").format(
                    paragraph_id=paragraph_id, error=str(e), traceback=traceback.format_exc()
                )
            )
            ListenerManagement.update_status(
                QuerySet(Paragraph).filter(id=paragraph_id), TaskType.TOKENIZE, State.FAILURE
            )
        finally:
            maxkb_logger.info(_("End--->Tokenize paragraph: {paragraph_id}").format(paragraph_id=paragraph_id))

    @staticmethod
    def get_tokenize_paragraph_apply(is_the_task_interrupted, post_apply=lambda: None):
        def tokenize_paragraph_apply(paragraph_list):
            for paragraph in paragraph_list:
                if is_the_task_interrupted():
                    break
                ListenerManagement.tokenize_by_paragraph(str(paragraph.get("id")))
            post_apply()

        return tokenize_paragraph_apply

    @staticmethod
    def get_aggregation_document_status(document_id):
        def aggregation_document_status():
            sql = get_file_content(
                os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "update_document_status_meta.sql")
            )
            native_update({"document_custom_sql": QuerySet(Document).filter(id=document_id)}, sql, with_table_name=True)

        return aggregation_document_status

    @staticmethod
    def get_aggregation_document_status_by_knowledge_id(knowledge_id):
        def aggregation_document_status():
            sql = get_file_content(
                os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "update_document_status_meta.sql")
            )
            native_update(
                {"document_custom_sql": QuerySet(Document).filter(knowledge_id=knowledge_id)}, sql, with_table_name=True
            )

        return aggregation_document_status

    @staticmethod
    def get_aggregation_document_status_by_query_set(queryset):
        def aggregation_document_status():
            sql = get_file_content(
                os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "update_document_status_meta.sql")
            )
            native_update({"document_custom_sql": queryset}, sql, with_table_name=True)

        return aggregation_document_status

    @staticmethod
    def post_update_document_status(document_id, task_type: TaskType, *, task_failed=False):
        _document = QuerySet(Document).filter(id=document_id).first()
        if _document is None:
            return

        current = Status(_document.status)[task_type]
        paragraph_states = {
            Status(item["status"])[task_type] for item in _document.status_meta.get("aggs", []) if item["count"] > 0
        }
        if current in (State.REVOKE, State.REVOKED):
            state = State.REVOKED
        elif task_failed or State.FAILURE in paragraph_states:
            state = State.FAILURE
        elif task_type == TaskType.GENERATE_PROBLEM and State.STARTED in paragraph_states:
            state = State.STARTED
        elif task_type == TaskType.GENERATE_PROBLEM and State.PENDING in paragraph_states:
            state = State.PENDING
        else:
            state = State.SUCCESS
        ListenerManagement.update_status(QuerySet(Document).filter(id=document_id), task_type, state)

        ListenerManagement.update_status(
            QuerySet(Paragraph)
            .annotate(
                reversed_status=Reverse("status"),
                task_type_status=Substr("reversed_status", task_type.value, 1),
            )
            .filter(task_type_status=State.REVOKE.value)
            .filter(document_id=document_id)
            .values("id"),
            task_type,
            State.REVOKED,
        )

    @staticmethod
    def update_status(query_set: QuerySet, taskType: TaskType, state: State):
        exec_sql = get_file_content(
            os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "update_paragraph_status.sql")
        )
        bit_number = len(TaskType)
        up_index = taskType.value - 1
        next_index = taskType.value + 1
        current_index = taskType.value
        status_number = state.value
        current_time = timezone.now().astimezone(timezone.get_default_timezone()).strftime("%Y-%m-%d %H:%M:%S.%f%z")
        params_dict = {
            "${bit_number}": bit_number,
            "${up_index}": up_index,
            "${status_number}": status_number,
            "${next_index}": next_index,
            "${table_name}": query_set.model._meta.db_table,
            "${current_index}": current_index,
            "${current_time}": current_time,
        }
        for key in params_dict:
            _value_ = params_dict[key]
            exec_sql = exec_sql.replace(key, str(_value_))
        lock.acquire()
        try:
            native_update(query_set, exec_sql)
        finally:
            lock.release()

    @staticmethod
    def embedding_by_document(document_id, embedding_model: MaxKBBaseEmbeddingModel, state_list=None):
        """
        向量化文档
        @param state_list:
        @param document_id: 文档id
        @param embedding_model 向量模型
        :return: None
        """
        if state_list is None:
            state_list = [State.PENDING, State.SUCCESS, State.FAILURE, State.REVOKE, State.REVOKED]
        rlock = RedisLock()
        if not rlock.try_lock("embedding:" + str(document_id)):
            return
        try:

            def is_the_task_interrupted():
                document = QuerySet(Document).filter(id=document_id).first()
                if document is None or Status(document.status)[TaskType.EMBEDDING] == State.REVOKE:
                    return True
                return False

            if is_the_task_interrupted():
                return
            maxkb_logger.info(_("Start--->Embedding document: {document_id}").format(document_id=document_id))
            # 批量修改状态为PADDING
            ListenerManagement.update_status(
                QuerySet(Document).filter(id=document_id), TaskType.EMBEDDING, State.STARTED
            )

            # 根据段落进行向量化处理
            page_desc(
                QuerySet(Paragraph)
                .annotate(
                    reversed_status=Reverse("status"),
                    task_type_status=Substr("reversed_status", TaskType.EMBEDDING.value, 1),
                )
                .filter(task_type_status__in=state_list, document_id=document_id)
                .values("id"),
                5,
                ListenerManagement.get_embedding_paragraph_apply(
                    embedding_model,
                    is_the_task_interrupted,
                    ListenerManagement.get_aggregation_document_status(document_id),
                ),
                is_the_task_interrupted,
            )
            # 检查是否存在索引
            if not is_the_task_interrupted():
                create_knowledge_index(document_id=document_id)
        except Exception as e:
            maxkb_logger.error(
                _("Vectorized document: {document_id} error {error} {traceback}").format(
                    document_id=document_id, error=str(e), traceback=traceback.format_exc()
                )
            )
        finally:
            try:
                ListenerManagement.post_update_document_status(document_id, TaskType.EMBEDDING)
                ListenerManagement.get_aggregation_document_status(document_id)()
                maxkb_logger.info(_("End--->Embedding document: {document_id}").format(document_id=document_id))
            finally:
                rlock.un_lock("embedding:" + str(document_id))

    @staticmethod
    def embedding_by_knowledge(knowledge_id, embedding_model: MaxKBBaseEmbeddingModel):
        """
        向量化知识库
        @param knowledge_id: 知识库id
        @param embedding_model 向量模型
        :return: None
        """
        maxkb_logger.info(_("Start--->Embedding knowledge: {knowledge_id}").format(knowledge_id=knowledge_id))
        try:
            ListenerManagement.delete_embedding_by_knowledge(knowledge_id)
            document_list = QuerySet(Document).filter(knowledge_id=knowledge_id)
            maxkb_logger.info(_("Start--->Embedding document: {document_list}").format(document_list=document_list))
            for document in document_list:
                ListenerManagement.embedding_by_document(document.id, embedding_model=embedding_model)
        except Exception as e:
            maxkb_logger.error(
                _("Vectorized knowledge: {knowledge_id} error {error} {traceback}").format(
                    knowledge_id=knowledge_id, error=str(e), traceback=traceback.format_exc()
                )
            )
        finally:
            maxkb_logger.info(_("End--->Embedding knowledge: {knowledge_id}").format(knowledge_id=knowledge_id))

    @staticmethod
    def delete_embedding_by_document(document_id):
        VectorStore.get_embedding_vector().delete_by_document_id(document_id)

    @staticmethod
    def delete_embedding_by_document_list(document_id_list: List[str]):
        VectorStore.get_embedding_vector().delete_by_document_id_list(document_id_list)

    @staticmethod
    def delete_embedding_by_knowledge(knowledge_id):
        VectorStore.get_embedding_vector().delete_by_knowledge_id(knowledge_id)

    @staticmethod
    def delete_embedding_by_paragraph(paragraph_id):
        VectorStore.get_embedding_vector().delete_by_paragraph_id(paragraph_id)

    @staticmethod
    def delete_embedding_by_source(source_id):
        VectorStore.get_embedding_vector().delete_by_source_id(source_id, SourceType.PROBLEM)

    @staticmethod
    def disable_embedding_by_paragraph(paragraph_id):
        VectorStore.get_embedding_vector().update_by_paragraph_id(paragraph_id, {"is_active": False})

    @staticmethod
    def enable_embedding_by_paragraph(paragraph_id):
        VectorStore.get_embedding_vector().update_by_paragraph_id(paragraph_id, {"is_active": True})

    @staticmethod
    def update_problem(args: UpdateProblemArgs):
        problem_paragraph_mapping_list = QuerySet(ProblemParagraphMapping).filter(problem_id=args.problem_id)
        embed_value = args.embedding_model.embed_query(args.problem_content)
        VectorStore.get_embedding_vector().update_by_source_ids(
            [v.id for v in problem_paragraph_mapping_list], {"embedding": embed_value}
        )

    @staticmethod
    def update_embedding_knowledge_id(args: UpdateEmbeddingKnowledgeIdArgs):
        VectorStore.get_embedding_vector().update_by_paragraph_ids(
            args.paragraph_id_list, {"knowledge_id": args.target_knowledge_id}
        )

    @staticmethod
    def update_embedding_document_id(args: UpdateEmbeddingDocumentIdArgs):
        if args.target_embedding_model is None:
            VectorStore.get_embedding_vector().update_by_paragraph_ids(
                args.paragraph_id_list,
                {"document_id": args.target_document_id, "knowledge_id": args.target_knowledge_id},
            )
        else:
            ListenerManagement.embedding_by_paragraph_list(
                args.paragraph_id_list, embedding_model=args.target_embedding_model
            )

    @staticmethod
    def delete_embedding_by_source_ids(source_ids: List[str]):
        VectorStore.get_embedding_vector().delete_by_source_ids(source_ids, SourceType.PROBLEM)

    @staticmethod
    def delete_embedding_by_paragraph_ids(paragraph_ids: List[str]):
        VectorStore.get_embedding_vector().delete_by_paragraph_ids(paragraph_ids)

    @staticmethod
    def delete_embedding_by_knowledge_id_list(source_ids: List[str]):
        VectorStore.get_embedding_vector().delete_by_knowledge_id_list(source_ids)

    @staticmethod
    def hit_test(
        query_text,
        knowledge_id: list[str],
        exclude_document_id_list: list[str],
        top_number: int,
        similarity: float,
        search_mode: SearchMode,
        embedding: MaxKBBaseEmbeddingModel,
        image_list: list[str] | None = None,
    ):
        return VectorStore.get_embedding_vector().hit_test(
            query_text,
            knowledge_id,
            exclude_document_id_list,
            top_number,
            similarity,
            search_mode,
            embedding,
            image_list,
        )

    @staticmethod
    def tokenize_by_document(document_id, state_list):
        if state_list is None:
            state_list = [State.PENDING, State.SUCCESS, State.FAILURE, State.REVOKE, State.REVOKED]
        rlock = RedisLock()
        if not rlock.try_lock("tokenize:" + str(document_id)):
            return
        try:

            def is_the_task_interrupted():
                document = QuerySet(Document).filter(id=document_id).first()
                if document is None or Status(document.status)[TaskType.TOKENIZE] == State.REVOKE:
                    return True
                return False

            if is_the_task_interrupted():
                return
            maxkb_logger.info(_("Start--->Tokenize document: {document_id}").format(document_id=document_id))
            # 批量修改状态为PADDING
            ListenerManagement.update_status(
                QuerySet(Document).filter(id=document_id), TaskType.TOKENIZE, State.STARTED
            )

            # 根据段落进行向量化处理
            page_desc(
                QuerySet(Paragraph)
                .annotate(
                    reversed_status=Reverse("status"),
                    task_type_status=Coalesce(
                        NullIf(Substr("reversed_status", TaskType.TOKENIZE.value, 1), Value("")),
                        Value("n"),
                    ),
                )
                .filter(task_type_status__in=state_list, document_id=document_id)
                .values("id"),
                5,
                ListenerManagement.get_tokenize_paragraph_apply(
                    is_the_task_interrupted,
                    ListenerManagement.get_aggregation_document_status(document_id),
                ),
                is_the_task_interrupted,
            )
        except Exception as e:
            maxkb_logger.error(
                _("Tokenize document: {document_id} error {error} {traceback}").format(
                    document_id=document_id, error=str(e), traceback=traceback.format_exc()
                )
            )
        finally:
            ListenerManagement.post_update_document_status(document_id, TaskType.TOKENIZE)
            ListenerManagement.get_aggregation_document_status(document_id)()
            maxkb_logger.info(_("End--->Tokenize document: {document_id}").format(document_id=document_id))
            rlock.un_lock("tokenize:" + str(document_id))
