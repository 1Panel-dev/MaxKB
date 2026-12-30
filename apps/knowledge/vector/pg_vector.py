# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： pg_vector.py
@date：2023/10/19 15:28
@desc:
"""

import json
import os
from abc import ABC, abstractmethod
from typing import Dict, List

import uuid_utils.compat as uuid
from django.contrib.postgres.search import SearchVector
from django.db.models import QuerySet, Value
from django.utils.translation import gettext_lazy as _
from models_provider.base_model_provider import MaxKBBaseEmbeddingModel

from common.db.search import generate_sql_by_query_dict
from common.db.sql_execute import select_list, sql_execute, update_execute
from common.exception.app_exception import AppApiException
from common.utils.common import get_file_content
from common.utils.logger import maxkb_logger
from common.utils.ts_vecto_util import to_ts_vector
from knowledge.models import Embedding, SearchMode, SourceType, Termbase
from knowledge.vector.base_vector import (
    BaseVectorStore,
    build_search_vector,
    normalize_for_embedding,
    normalize_search_results,
)
from knowledge.vector.pg_fulltext import prepare_text_query
from maxkb.conf import PROJECT_DIR


def _shared_text_query(query_text, knowledge_id_list, search_mode):
    # 仅在本次分库召回之间共享，避免缓存过期术语或在图片查询中分词。
    if len(knowledge_id_list) > 1 and search_mode in (SearchMode.keywords, SearchMode.blend):
        return prepare_text_query(query_text, knowledge_id_list)
    return None


class PGVector(BaseVectorStore):
    def _delete_by_filter(self, filter_kwargs: Dict):
        Embedding.objects.filter(**filter_kwargs).delete()

    def update_by_source_ids(self, source_ids: List[str], instance: Dict):
        QuerySet(Embedding).filter(source_id__in=source_ids).update(**instance)

    def vector_is_create(self) -> bool:
        # 项目启动默认是创建好的 不需要再创建
        return True

    def vector_create(self):
        return True

    def ensure_knowledge_index(self, knowledge_id: str, dim: int = None):
        # pgvector 按 knowledge_id 建局部 HNSW 索引，超过 2000 维不建
        sql = f"SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'embedding' AND indexname = 'embedding_hnsw_idx_{knowledge_id}'"
        index = sql_execute(sql, [])
        if not index:
            sql = (
                "SELECT vector_dims(embedding) AS dims FROM embedding "
                "WHERE knowledge_id = %s AND embedding IS NOT NULL LIMIT 1"
            )
            result = sql_execute(sql, [knowledge_id])
            if len(result) == 0:
                return
            dims = result[0]["dims"]
            # 超过2000维度不创建索引，pgvector hnsw索引不支持超过2000维度
            if dims < 2000:
                sql = f"""CREATE INDEX "embedding_hnsw_idx_{knowledge_id}" ON embedding USING hnsw ((embedding::vector({dims})) vector_cosine_ops) WHERE knowledge_id = '{knowledge_id}'"""
                update_execute(sql, [])
                maxkb_logger.info(f"Created index for knowledge ID: {knowledge_id}")

    def drop_knowledge_index(self, knowledge_id: str):
        sql = f"SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'embedding' AND indexname = 'embedding_hnsw_idx_{knowledge_id}'"
        index = sql_execute(sql, [])
        if index:
            sql = f'DROP INDEX "embedding_hnsw_idx_{knowledge_id}"'
            update_execute(sql, [])
            maxkb_logger.info(f"Dropped index for knowledge ID: {knowledge_id}")

    def _save(
        self,
        text,
        source_type: SourceType,
        knowledge_id: str,
        document_id: str,
        paragraph_id: str,
        source_id: str,
        is_active: bool,
        embedding: MaxKBBaseEmbeddingModel,
    ):
        text = normalize_for_embedding(text)
        text_embedding = [float(x) for x in embedding.embed_query(text)]
        terms = list(
            QuerySet(Termbase)
            .filter(
                knowledge_id=knowledge_id,
            )
            .values_list("content", flat=True)
        )
        embedding = Embedding(
            id=uuid.uuid7(),
            knowledge_id=knowledge_id,
            document_id=document_id,
            is_active=is_active,
            paragraph_id=paragraph_id,
            source_id=source_id,
            embedding=text_embedding,
            source_type=source_type,
            search_vector=SearchVector(Value(to_ts_vector(text, user_words=terms)), config="simple"),
        )
        embedding.save()
        return True

    def _batch_save(self, text_list: List[Dict], embedding: MaxKBBaseEmbeddingModel, is_the_task_interrupted):
        texts = [normalize_for_embedding(row.get("text")) for row in text_list]
        terms = {
            kid: list(QuerySet(Termbase).filter(knowledge_id=kid).values_list("content", flat=True))
            for kid in {row["knowledge_id"] for row in text_list}
        }
        embeddings = embedding.embed_documents(texts)
        if len(embeddings) != len(texts):
            raise AppApiException(500, _("The embedding model returned an incomplete result"))
        embedding_list = [
            Embedding(
                id=uuid.uuid7(),
                document_id=text_list[index].get("document_id"),
                paragraph_id=text_list[index].get("paragraph_id"),
                knowledge_id=text_list[index].get("knowledge_id"),
                is_active=text_list[index].get("is_active", True),
                source_id=text_list[index].get("source_id"),
                source_type=text_list[index].get("source_type"),
                embedding=[float(x) for x in embeddings[index]],
                search_vector=build_search_vector(
                    texts[index],
                    terms[text_list[index]["knowledge_id"]],
                    text_list[index].get("title"),
                ),
            )
            for index in range(0, len(texts))
        ]
        if not is_the_task_interrupted():
            self.save_embeddings(embedding_list)
        return True

    def save_embeddings(self, rows: list[Embedding]) -> None:
        if rows:
            Embedding.objects.bulk_create(rows)

    def hit_test(
        self,
        query_text,
        knowledge_id_list: list[str],
        exclude_document_id_list: list[str],
        top_number: int,
        similarity: float,
        search_mode: SearchMode,
        embedding: MaxKBBaseEmbeddingModel,
        image_list: list[str] | None = None,
        document_id_list: list[str] | None = None,
        exclude_paragraph_id_list: list[str] | None = None,
    ):
        if knowledge_id_list is None or len(knowledge_id_list) == 0 or document_id_list == []:
            return []
        image_list = list(image_list or [])
        exclude_dict = {}
        query_text = normalize_for_embedding(query_text)
        if exclude_document_id_list is not None and len(exclude_document_id_list) > 0:
            exclude_dict.__setitem__("document_id__in", exclude_document_id_list)

        if image_list and not embedding.supports_image_embedding():
            raise AppApiException(500, _("The current embedding model does not support image embedding"))

        query_units = []
        if search_mode == SearchMode.keywords:
            if not query_text:
                return []
            query_units.append({"type": "text", "embedding": []})
        else:
            if query_text:
                query_units.append({"type": "text", "embedding": embedding.embed_query(query_text)})
            if image_list:
                image_embeddings = embedding.embed_images(image_list)
                if len(image_embeddings) != len(image_list):
                    raise AppApiException(500, _("The image embedding model returned an incomplete result"))
                query_units.extend({"type": "image", "embedding": value} for value in image_embeddings)

        if not query_units:
            return []

        # Query each text/image vector independently and keep the best score for each
        # paragraph. This avoids averaging unrelated images and preserves image-to-image
        # retrieval in the provider's shared multimodal vector space.
        all_results = []
        for query_unit_index, query_unit in enumerate(query_units):
            unit_search_mode = search_mode
            if query_unit["type"] == "image" and search_mode == SearchMode.blend:
                unit_search_mode = SearchMode.embedding
            search_handle = next(
                (handle for handle in search_handle_list if handle.support(unit_search_mode)),
                None,
            )
            if search_handle is None:
                continue

            text_query = _shared_text_query(query_text, knowledge_id_list, unit_search_mode)
            # Query per knowledge base to leverage per-KB partial HNSW indexes
            # (WHERE knowledge_id = '{k_id}'), which won't be used with knowledge_id__in.
            for knowledge_id in knowledge_id_list:
                query_set = (
                    QuerySet(Embedding).filter(knowledge_id=knowledge_id, is_active=True).exclude(**exclude_dict)
                )
                if document_id_list is not None:
                    query_set = query_set.filter(document_id__in=document_id_list)
                if exclude_paragraph_id_list:
                    query_set = query_set.exclude(paragraph_id__in=exclude_paragraph_id_list)
                results = search_handle.handle(
                    query_set,
                    query_text,
                    query_unit["embedding"],
                    top_number,
                    similarity,
                    unit_search_mode,
                    knowledge_id_list,
                    text_query=text_query,
                )
                all_results.extend(
                    {
                        **result,
                        "query_unit_type": query_unit["type"],
                        "query_unit_index": query_unit_index,
                    }
                    for result in results
                )

        best_result_by_paragraph = {}
        for result in all_results:
            paragraph_id = str(result.get("paragraph_id"))
            score = result.get("comprehensive_score", result.get("similarity", 0)) or 0
            previous = best_result_by_paragraph.get(paragraph_id)
            if previous is None:
                best_result_by_paragraph[paragraph_id] = result
                continue
            previous_score = previous.get("comprehensive_score", previous.get("similarity", 0)) or 0
            if score > previous_score:
                best_result_by_paragraph[paragraph_id] = result

        result_list = list(best_result_by_paragraph.values())
        result_list.sort(
            key=lambda item: item.get("comprehensive_score", item.get("similarity", 0)) or 0,
            reverse=True,
        )
        return result_list[:top_number]

    def query(
        self,
        query_text: str,
        query_embedding: List[float],
        knowledge_id_list: list[str],
        document_id_list: list[str],
        exclude_document_id_list: list[str],
        exclude_paragraph_list: list[str],
        is_active: bool,
        top_n: int,
        similarity: float,
        search_mode: SearchMode,
    ):
        exclude_dict = {}
        if knowledge_id_list is None or len(knowledge_id_list) == 0:
            return []
        for search_handle in search_handle_list:
            if search_handle.support(search_mode):
                # Query per knowledge base to leverage per-KB partial HNSW indexes
                # (WHERE knowledge_id = '{k_id}'), which won't be used with knowledge_id__in
                def build_query_set(kid):
                    qs = QuerySet(Embedding).filter(knowledge_id=kid, is_active=is_active)
                    if document_id_list is not None and len(document_id_list) > 0:
                        qs = qs.filter(document_id__in=document_id_list)
                    if exclude_document_id_list is not None and len(exclude_document_id_list) > 0:
                        qs = qs.exclude(document_id__in=exclude_document_id_list)
                    if exclude_paragraph_list is not None and len(exclude_paragraph_list) > 0:
                        qs = qs.exclude(paragraph_id__in=exclude_paragraph_list)
                    qs = qs.exclude(**exclude_dict)
                    return qs

                if len(knowledge_id_list) == 1:
                    query_set = build_query_set(knowledge_id_list[0])
                    return search_handle.handle(
                        query_set, query_text, query_embedding, top_n, similarity, search_mode, knowledge_id_list
                    )
                else:
                    text_query = _shared_text_query(query_text, knowledge_id_list, search_mode)
                    all_results = []
                    for kid in knowledge_id_list:
                        query_set = build_query_set(kid)
                        results = search_handle.handle(
                            query_set,
                            query_text,
                            query_embedding,
                            top_n,
                            similarity,
                            search_mode,
                            knowledge_id_list,
                            text_query=text_query,
                        )
                        all_results.extend(results)
                    all_results.sort(key=lambda x: x.get("similarity", x.get("comprehensive_score", 0)), reverse=True)
                    return all_results[:top_n]

    def update_by_source_id(self, source_id: str, instance: Dict):
        QuerySet(Embedding).filter(source_id=source_id).update(**instance)

    def update_by_paragraph_id(self, paragraph_id: str, instance: Dict):
        QuerySet(Embedding).filter(paragraph_id=paragraph_id).update(**instance)

    def update_by_paragraph_ids(self, paragraph_id: str, instance: Dict):
        QuerySet(Embedding).filter(paragraph_id__in=paragraph_id).update(**instance)

    def delete_by_knowledge_id(self, knowledge_id: str):
        QuerySet(Embedding).filter(knowledge_id=knowledge_id).delete()

    def delete_by_knowledge_id_list(self, knowledge_id_list: List[str]):
        QuerySet(Embedding).filter(knowledge_id__in=knowledge_id_list).delete()

    def delete_by_document_id(self, document_id: str):
        QuerySet(Embedding).filter(document_id=document_id).delete()
        return True

    def delete_by_document_id_list(self, document_id_list: List[str]):
        if len(document_id_list) == 0:
            return True
        return QuerySet(Embedding).filter(document_id__in=document_id_list).delete()

    def delete_by_source_id(self, source_id: str, source_type: str):
        QuerySet(Embedding).filter(source_id=source_id, source_type=source_type).delete()
        return True

    def delete_by_paragraph_id(self, paragraph_id: str):
        QuerySet(Embedding).filter(paragraph_id=paragraph_id).delete()

    def delete_by_paragraph_ids(self, paragraph_ids: List[str]):
        QuerySet(Embedding).filter(paragraph_id__in=paragraph_ids).delete()


class ISearch(ABC):
    @abstractmethod
    def support(self, search_mode: SearchMode):
        pass

    @abstractmethod
    def handle(
        self,
        query_set,
        query_text,
        query_embedding,
        top_number: int,
        similarity: float,
        search_mode: SearchMode,
        knowledge_id_list: list[str] = None,
        text_query: tuple[str, list[str]] | None = None,
    ):
        pass


class EmbeddingSearch(ISearch):
    def handle(
        self,
        query_set,
        query_text,
        query_embedding,
        top_number: int,
        similarity: float,
        search_mode: SearchMode,
        knowledge_id_list: list[str] = None,
        text_query: tuple[str, list[str]] | None = None,
    ):
        exec_sql, exec_params = generate_sql_by_query_dict(
            {"embedding_query": query_set},
            select_string=get_file_content(
                os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "embedding_search.sql")
            ),
            with_table_name=True,
        )
        embedding_model = select_list(
            exec_sql,
            [
                len(query_embedding),
                json.dumps(query_embedding),
                *exec_params,
                len(query_embedding),
                json.dumps(query_embedding),
                top_number,
                similarity,
                top_number,
            ],
        )
        return normalize_search_results(embedding_model)

    def support(self, search_mode: SearchMode):
        return search_mode.value == SearchMode.embedding.value


class KeywordsSearch(ISearch):
    def handle(
        self,
        query_set,
        query_text,
        query_embedding,
        top_number: int,
        similarity: float,
        search_mode: SearchMode,
        knowledge_id_list: list[str] = None,
        text_query: tuple[str, list[str]] | None = None,
    ):
        exec_sql, exec_params = generate_sql_by_query_dict(
            {"keywords_query": query_set},
            select_string=get_file_content(
                os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "keywords_search.sql")
            ),
            with_table_name=True,
        )
        ts_query, words = text_query or prepare_text_query(query_text, knowledge_id_list)
        if not words:
            return []
        embedding_model = select_list(
            exec_sql,
            [
                words,
                len(words),
                ts_query,
                *exec_params,
                ts_query,
                similarity,
                top_number,
            ],
        )
        return normalize_search_results(embedding_model)

    def support(self, search_mode: SearchMode):
        return search_mode.value == SearchMode.keywords.value


class BlendSearch(ISearch):
    def handle(
        self,
        query_set,
        query_text,
        query_embedding,
        top_number: int,
        similarity: float,
        search_mode: SearchMode,
        knowledge_id_list: list[str] = None,
        text_query: tuple[str, list[str]] | None = None,
    ):
        exec_sql, exec_params = generate_sql_by_query_dict(
            {"embedding_query": query_set},
            select_string=get_file_content(os.path.join(PROJECT_DIR, "apps", "knowledge", "sql", "blend_search.sql")),
            with_table_name=True,
        )
        ts_query, words = text_query or prepare_text_query(query_text, knowledge_id_list)
        embedding_model = select_list(
            exec_sql,
            [
                len(query_embedding),
                json.dumps(query_embedding),
                *exec_params,
                len(query_embedding),
                json.dumps(query_embedding),
                top_number,
                ts_query,
                words,
                max(len(words), 1),
                ts_query,
                similarity,
                top_number,
            ],
        )
        return normalize_search_results(embedding_model)

    def support(self, search_mode: SearchMode):
        return search_mode.value == SearchMode.blend.value


search_handle_list = [EmbeddingSearch(), KeywordsSearch(), BlendSearch()]
