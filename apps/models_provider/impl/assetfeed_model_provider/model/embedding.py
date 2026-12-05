# coding=utf-8
"""
    @project: MaxKB
    @file： embedding.py
    @desc: AssetFeed embedding model
"""
from typing import Dict, List

from common.utils.provider_request import provider_request
from models_provider.base_model_provider import MaxKBBaseModel

ASSETFEED_API_BASE = 'https://api.assetfeed.com/api/v1/models'
MAX_BATCH = 64


class AssetFeedEmbeddingModel(MaxKBBaseModel):
    def __init__(self, api_key: str, model_name: str):
        self.api_key = api_key
        self.model_name = model_name

    def is_cache_model(self):
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        return AssetFeedEmbeddingModel(api_key=model_credential.get('api_key'), model_name=model_name)

    def _embed(self, texts: List[str], input_type: str) -> List[List[float]]:
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        result = []
        for i in range(0, len(texts), MAX_BATCH):
            payload = {"model": self.model_name, "input": texts[i:i + MAX_BATCH], "input_type": input_type}
            response = provider_request("POST", f"{ASSETFEED_API_BASE}/embeddings", json=payload, headers=headers)
            if response.status_code != 200:
                raise RuntimeError(f"AssetFeed embeddings request failed: HTTP {response.status_code}")
            data = sorted(response.json()['data'], key=lambda item: item['index'])
            result.extend(item['embedding'] for item in data)
        return result

    def embed_query(self, text: str) -> List[float]:
        return self._embed([text], 'query')[0]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self._embed(texts, 'document')
