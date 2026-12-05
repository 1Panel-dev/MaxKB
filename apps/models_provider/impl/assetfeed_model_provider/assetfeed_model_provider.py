# coding=utf-8
"""
    @project: MaxKB
    @file： assetfeed_model_provider.py
    @desc: AssetFeed model provider (embedding and reranker)
"""
import os

from common.utils.common import get_file_content
from maxkb.conf import PROJECT_DIR
from models_provider.base_model_provider import IModelProvider, ModelProvideInfo, ModelInfo, \
    ModelTypeConst, ModelInfoManage
from models_provider.impl.assetfeed_model_provider.credential.embedding import AssetFeedEmbeddingCredential
from models_provider.impl.assetfeed_model_provider.credential.reranker import AssetFeedRerankerCredential
from models_provider.impl.assetfeed_model_provider.model.embedding import AssetFeedEmbeddingModel
from models_provider.impl.assetfeed_model_provider.model.reranker import AssetFeedReranker

assetfeed_embedding_credential = AssetFeedEmbeddingCredential()
assetfeed_reranker_credential = AssetFeedRerankerCredential()

model_info_embedding_list = [
    ModelInfo('assetfeed/assetfeed-embed-v1', '', ModelTypeConst.EMBEDDING,
              assetfeed_embedding_credential, AssetFeedEmbeddingModel),
]
model_rerank_list = [
    ModelInfo('assetfeed/assetfeed-rerank-v1', '', ModelTypeConst.RERANKER,
              assetfeed_reranker_credential, AssetFeedReranker),
]
model_info_manage = (
    ModelInfoManage.builder()
    .append_model_info_list(model_info_embedding_list)
    .append_default_model_info(model_info_embedding_list[0])
    .append_model_info_list(model_rerank_list)
    .append_default_model_info(model_rerank_list[0])
    .build()
)


class AssetFeedModelProvider(IModelProvider):

    def get_model_info_manage(self):
        return model_info_manage

    def get_model_provide_info(self):
        return ModelProvideInfo(provider='model_assetfeed_provider', name='AssetFeed', icon=get_file_content(
            os.path.join(PROJECT_DIR, "apps", 'models_provider', 'impl', 'assetfeed_model_provider',
                         'icon', 'assetfeed_icon_svg')))
