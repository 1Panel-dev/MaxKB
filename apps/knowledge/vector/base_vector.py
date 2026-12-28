# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： base_vector.py
@date：2023/10/18 19:16
@desc:
"""

import json
import re
import threading
from abc import ABC, abstractmethod
from collections.abc import Collection
from functools import reduce
from typing import Dict, List
from uuid import UUID

from common.chunk import text_to_chunk
from common.utils.common import sub_array
from common.utils.ts_vecto_util import to_ts_vector
from django.contrib.postgres.search import SearchVector
from django.db.models import Value
from models_provider.base_model_provider import MaxKBBaseEmbeddingModel

from knowledge.models import Embedding, SearchMode, SourceType

lock = threading.Lock()

RE_MARKDOWN_IMAGE = re.compile(r"!\[(?P<caption>(?:\\.|[^\]\\])*)\]\((?:\\.|[^()\\]|\([^()]*\))*\)")
RE_IMAGE_FILENAME = re.compile(r"\S+\.(?:png|jpe?g|gif|webp|svg|bmp|tiff?|ico)", re.IGNORECASE)


def _image_retrieval_text(match):
    caption = re.sub(r"\\([\\\[\]])", r"\1", match.group("caption")).strip()
    return "\n" if RE_IMAGE_FILENAME.fullmatch(caption) else f"\n{caption}\n"


def chunk_data(data: Dict):
    if str(data.get("source_type")) == str(SourceType.PARAGRAPH.value):
        text = data.get("text")
        paragraph_text = data.get("paragraph_content", text)
        retrieval_text, image_count = RE_MARKDOWN_IMAGE.subn(_image_retrieval_text, paragraph_text or "")
        if image_count:
            # Stored chunks may already split image markup and file IDs in half.
            # Clean the complete text before splitting, including when rebuilding old embeddings.
            chunk_list = text_to_chunk(retrieval_text, data.get("child_length") or 256)
        else:
            chunk_list = data.get("chunks") if data.get("chunks") else text_to_chunk(text)
        return [{**data, "text": chunk} for chunk in chunk_list]
    return [data]


def chunk_data_list(data_list: List[Dict]):
    result = [chunk_data(data) for data in data_list]
    return reduce(lambda x, y: [*x, *y], result, [])


# 预编译正则，性能更好
RE_EMOJI = re.compile(
    r"[\U0001F300-\U0001FAFF]"  # Emoji
    r"|[\u2600-\u27BF]"  # Dingbats / Symbols（⚓ 在这）
    r"|[\uFE0E\uFE0F]",  # Variation Selectors
    flags=re.UNICODE,
)

RE_WHITESPACE = re.compile(r"\s+")


def normalize_for_embedding(text: str) -> str:
    if not text:
        return ""

    text = RE_EMOJI.sub("", text)
    text = RE_WHITESPACE.sub(" ", text)
    return text.strip()


def build_search_vector(text: str, user_words: List[str] = None, title: str = None):
    """生成全文索引，段落标题与正文同等对待"""

    def to_vector(value):
        return SearchVector(Value(to_ts_vector(value, user_words=user_words)), config="simple")

    title = normalize_for_embedding(title)
    return to_vector(text) + to_vector(title) if title else to_vector(text)


def normalize_search_results(results: List[Dict]) -> List[Dict]:
    # Raw SQL cursors return JSONField values as strings, without ORM conversion.
    for result in results:
        meta = result.get("meta")
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except json.JSONDecodeError:
                meta = {}
        result["meta"] = meta if isinstance(meta, dict) else {}
    return results


class BaseVectorStore(ABC):
    vector_exists = False

    @abstractmethod
    def vector_is_create(self) -> bool:
        """
        判断向量库是否创建
        :return: 是否创建向量库
        """
        pass

    @abstractmethod
    def vector_create(self):
        """
        创建 向量库
        :return:
        """
        pass

    def ensure_knowledge_index(self, knowledge_id: str, dim: int = None):
        """
        创建知识库向量索引。默认空实现，由具体向量库按需覆盖
        （PGVector 建 HNSW，Milvus 建 collection）。
        :param knowledge_id: 知识库id
        :param dim: 向量维度（部分向量库建索引时需要）
        :return:
        """
        return None

    def drop_knowledge_index(self, knowledge_id: str):
        """
        删除知识库向量索引。默认空实现。
        :param knowledge_id: 知识库id
        :return:
        """
        return None

    def save_pre_handler(self):
        """
        插入前置处理器 主要是判断向量库是否创建
        :return: True
        """
        if not BaseVectorStore.vector_exists:
            if not self.vector_is_create():
                self.vector_create()
                BaseVectorStore.vector_exists = True
        return True

    def save(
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
        """
        插入向量数据
        :param source_id:  资源id
        :param knowledge_id: 知识库id
        :param text: 文本
        :param source_type: 资源类型
        :param document_id: 文档id
        :param is_active:   是否禁用
        :param embedding:   向量化处理器
        :param paragraph_id 段落id
        :return:  bool
        """
        self.save_pre_handler()
        data = {
            "document_id": document_id,
            "paragraph_id": paragraph_id,
            "knowledge_id": knowledge_id,
            "is_active": is_active,
            "source_id": source_id,
            "source_type": source_type,
            "text": text,
        }
        chunk_list = chunk_data(data)
        result = sub_array(chunk_list)
        for child_array in result:
            self._batch_save(child_array, embedding, lambda: False)

    def batch_save(self, data_list: List[Dict], embedding: MaxKBBaseEmbeddingModel, is_the_task_interrupted):
        """
        批量插入
        @param data_list: 数据列表
        @param embedding: 向量化处理器
        @param is_the_task_interrupted: 判断是否中断任务
        :return: bool
        """
        self.save_pre_handler()
        chunk_list = chunk_data_list(data_list)
        result = sub_array(chunk_list)
        for child_array in result:
            if not is_the_task_interrupted():
                self._batch_save(child_array, embedding, is_the_task_interrupted)
            else:
                break

    @abstractmethod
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
        pass

    @abstractmethod
    def _batch_save(self, text_list: List[Dict], embedding: MaxKBBaseEmbeddingModel, is_the_task_interrupted):
        pass

    @abstractmethod
    def save_embeddings(self, rows: list[Embedding]) -> None:
        """Persist already encoded units with their source metadata and full-text fields."""

    def search(
        self,
        query_text,
        knowledge_id_list: list[str],
        exclude_document_id_list: list[str],
        exclude_paragraph_list: list[str],
        is_active: bool,
        embedding: MaxKBBaseEmbeddingModel,
    ):
        if knowledge_id_list is None or len(knowledge_id_list) == 0:
            return []
        query_text = normalize_for_embedding(query_text)
        query_embedding = embedding.embed_query(query_text)
        result = self.query(
            query_text,
            query_embedding,
            knowledge_id_list,
            None,
            exclude_document_id_list,
            exclude_paragraph_list,
            is_active,
            3,
            0.65,
            SearchMode.embedding,
        )
        return result[0] if result else None

    @abstractmethod
    def query(
        self,
        query_text: str,
        query_embedding: List[float],
        knowledge_id_list: list[str],
        document_id_list: list[str] | None,
        exclude_document_id_list: list[str],
        exclude_paragraph_list: list[str],
        is_active: bool,
        top_n: int,
        similarity: float,
        search_mode: SearchMode,
    ):
        pass

    @abstractmethod
    def hit_test(
        self,
        query_text,
        knowledge_id: list[str],
        exclude_document_id_list: list[str],
        top_number: int,
        similarity: float,
        search_mode: SearchMode,
        embedding: MaxKBBaseEmbeddingModel,
        image_list: list[str] | None = None,
        document_id_list: list[str] | None = None,
        exclude_paragraph_id_list: list[str] | None = None,
    ):
        pass

    @abstractmethod
    def update_by_paragraph_id(self, paragraph_id: str, instance: Dict):
        pass

    @abstractmethod
    def update_by_paragraph_ids(self, paragraph_ids: str, instance: Dict):
        pass

    @abstractmethod
    def update_by_source_id(self, source_id: str, instance: Dict):
        pass

    @abstractmethod
    def update_by_source_ids(self, source_ids: List[str], instance: Dict):
        pass

    @abstractmethod
    def delete_by_knowledge_id(self, knowledge_id: str):
        pass

    @abstractmethod
    def delete_by_document_id(self, document_id: str):
        pass

    @abstractmethod
    def delete_by_document_id_list(self, document_id_list: List[str]):
        pass

    @abstractmethod
    def delete_by_knowledge_id_list(self, knowledge_id_list: List[str]):
        pass

    @abstractmethod
    def delete_by_source_id(self, source_id: str, source_type: str):
        pass

    def delete_by_source_ids(
        self, source_ids: Collection[str], source_type: SourceType, *, paragraph_id: str | UUID | None = None
    ) -> None:
        if not source_ids:
            return
        filters = {"source_id__in": source_ids, "source_type": source_type}
        if paragraph_id is not None:
            filters["paragraph_id"] = paragraph_id
        self._delete_by_filter(filters)

    @abstractmethod
    def _delete_by_filter(self, filter_kwargs: Dict):
        pass

    @abstractmethod
    def delete_by_paragraph_id(self, paragraph_id: str):
        pass

    @abstractmethod
    def delete_by_paragraph_ids(self, paragraph_ids: List[str]):
        pass
