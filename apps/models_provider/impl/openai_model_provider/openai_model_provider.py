# coding=utf-8
"""
@project: maxkb
@Author：虎
@file： openai_model_provider.py
@date：2024/3/28 16:26
@desc:
"""

import os

from common.utils.common import get_file_content
from models_provider.base_model_provider import (
    IModelProvider,
    ModelProvideInfo,
    ModelInfo,
    ModelTypeConst,
    ModelInfoManage,
)
from models_provider.impl.openai_model_provider.credential.embedding import OpenAIEmbeddingCredential
from models_provider.impl.openai_model_provider.credential.image import OpenAIImageModelCredential
from models_provider.impl.openai_model_provider.credential.llm import OpenAILLMModelCredential
from models_provider.impl.openai_model_provider.credential.stt import OpenAISTTModelCredential
from models_provider.impl.openai_model_provider.credential.tti import OpenAITextToImageModelCredential
from models_provider.impl.openai_model_provider.credential.tts import OpenAITTSModelCredential
from models_provider.impl.openai_model_provider.model.embedding import OpenAIEmbeddingModel
from models_provider.impl.openai_model_provider.model.image import OpenAIImage
from models_provider.impl.openai_model_provider.model.llm import OpenAIChatModel
from models_provider.impl.openai_model_provider.model.stt import OpenAISpeechToText
from models_provider.impl.openai_model_provider.model.tti import OpenAITextToImage
from models_provider.impl.openai_model_provider.model.tts import OpenAITextToSpeech
from maxkb.conf import PROJECT_DIR
from django.utils.translation import gettext_lazy as _

openai_llm_model_credential = OpenAILLMModelCredential()
openai_stt_model_credential = OpenAISTTModelCredential()
openai_tts_model_credential = OpenAITTSModelCredential()
openai_image_model_credential = OpenAIImageModelCredential()
openai_tti_model_credential = OpenAITextToImageModelCredential()
model_info_list = [
    ModelInfo("gpt-6-luna", "", ModelTypeConst.LLM, openai_llm_model_credential, OpenAIChatModel),
    ModelInfo("gpt-6.1-terra", "", ModelTypeConst.LLM, openai_llm_model_credential, OpenAIChatModel),
    ModelInfo("gpt-6.2-sol", "", ModelTypeConst.LLM, openai_llm_model_credential, OpenAIChatModel),
    ModelInfo("gpt-6.3-astra", "", ModelTypeConst.LLM, openai_llm_model_credential, OpenAIChatModel),
    ModelInfo(
        "gpt-4o",
        _("The latest GPT-4o, cheaper and faster than gpt-4-turbo, updated with OpenAI adjustments"),
        ModelTypeConst.LLM,
        openai_llm_model_credential,
        OpenAIChatModel,
    ),
    ModelInfo(
        "gpt-4o-mini",
        _("The latest gpt-4o-mini, cheaper and faster than gpt-4o, updated with OpenAI adjustments"),
        ModelTypeConst.LLM,
        openai_llm_model_credential,
        OpenAIChatModel,
    ),
    ModelInfo("whisper-1", "", ModelTypeConst.STT, openai_stt_model_credential, OpenAISpeechToText),
    ModelInfo("tts-1", "", ModelTypeConst.TTS, openai_tts_model_credential, OpenAITextToSpeech),
]
open_ai_embedding_credential = OpenAIEmbeddingCredential()
model_info_embedding_list = [
    ModelInfo(
        "text-embedding-ada-002", "", ModelTypeConst.EMBEDDING, open_ai_embedding_credential, OpenAIEmbeddingModel
    ),
    ModelInfo(
        "text-embedding-3-small", "", ModelTypeConst.EMBEDDING, open_ai_embedding_credential, OpenAIEmbeddingModel
    ),
    ModelInfo(
        "text-embedding-3-large", "", ModelTypeConst.EMBEDDING, open_ai_embedding_credential, OpenAIEmbeddingModel
    ),
]

model_info_image_list = [
    ModelInfo(
        "gpt-4o",
        _("The latest GPT-4o, cheaper and faster than gpt-4-turbo, updated with OpenAI adjustments"),
        ModelTypeConst.IMAGE,
        openai_image_model_credential,
        OpenAIImage,
    ),
    ModelInfo(
        "gpt-4o-mini",
        _("The latest gpt-4o-mini, cheaper and faster than gpt-4o, updated with OpenAI adjustments"),
        ModelTypeConst.IMAGE,
        openai_image_model_credential,
        OpenAIImage,
    ),
]

model_info_tti_list = [
    ModelInfo("dall-e-3", "", ModelTypeConst.TTI, openai_tti_model_credential, OpenAITextToImage),
]

model_info_manage = (
    ModelInfoManage.builder()
    .append_model_info_list(model_info_list)
    .append_default_model_info(model_info_list[0])
    .append_model_info_list(model_info_embedding_list)
    .append_default_model_info(model_info_embedding_list[0])
    .append_model_info_list(model_info_image_list)
    .append_default_model_info(model_info_image_list[0])
    .append_model_info_list(model_info_tti_list)
    .append_default_model_info(model_info_tti_list[0])
    .append_default_model_info(
        ModelInfo("whisper-1", "", ModelTypeConst.STT, openai_stt_model_credential, OpenAISpeechToText)
    )
    .append_default_model_info(
        ModelInfo("tts-1", "", ModelTypeConst.TTS, openai_tts_model_credential, OpenAITextToSpeech)
    )
    .build()
)


class OpenAIModelProvider(IModelProvider):
    dynamic_default_api_base = "https://api.openai.com/v1"

    def get_model_info_manage(self):
        return model_info_manage

    def get_model_provide_info(self):
        return ModelProvideInfo(
            provider="model_openai_provider",
            name="OpenAI",
            icon=get_file_content(
                os.path.join(
                    PROJECT_DIR, "apps", "models_provider", "impl", "openai_model_provider", "icon", "openai_icon_svg"
                )
            ),
        )
