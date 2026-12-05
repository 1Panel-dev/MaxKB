# coding=utf-8
"""
    @project: MaxKB
    @file： reranker.py
    @desc: AssetFeed reranker model
"""
from typing import Sequence, Optional, Dict

from langchain_core.callbacks import Callbacks
from langchain_core.documents import BaseDocumentCompressor, Document

from common.utils.provider_request import provider_request
from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.assetfeed_model_provider.model.embedding import ASSETFEED_API_BASE

MAX_DOCUMENTS = 100


class AssetFeedReranker(MaxKBBaseModel, BaseDocumentCompressor):
    model: Optional[str]
    api_key: Optional[str]
    top_n: Optional[int] = 3

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        return AssetFeedReranker(model=model_name, api_key=model_credential.get('api_key'),
                                 top_n=model_kwargs.get('top_n', 3))

    def compress_documents(self, documents: Sequence[Document], query: str, callbacks: Optional[Callbacks] = None) -> \
            Sequence[Document]:
        if not documents:
            return []
        # The API accepts at most 100 documents per request; extra documents are not scored.
        documents = list(documents)[:MAX_DOCUMENTS]
        payload = {"model": self.model, "query": query, "documents": [d.page_content for d in documents],
                   "top_n": min(self.top_n, len(documents))}
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        response = provider_request("POST", f"{ASSETFEED_API_BASE}/rerank", json=payload, headers=headers)
        if response.status_code != 200:
            raise RuntimeError(f"AssetFeed rerank request failed: HTTP {response.status_code}")
        return [Document(page_content=documents[item['index']].page_content,
                         metadata={'relevance_score': item['relevance_score']})
                for item in response.json().get('results', [])]
