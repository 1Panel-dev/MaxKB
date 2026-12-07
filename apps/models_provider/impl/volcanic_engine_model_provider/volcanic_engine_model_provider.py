#!/usr/bin/env python
# -*- coding: UTF-8 -*-
"""
@Project ：MaxKB
@File    ：gemini_model_provider.py
@Author  ：Brian Yang
@Date    ：5/13/24 7:47 AM
"""

import copy
import os

from common.utils.common import get_file_content
from models_provider.base_model_provider import (
    IModelProvider,
    ModelProvideInfo,
    ModelInfo,
    ModelTypeConst,
    ModelInfoManage,
)
from models_provider.impl.openai_model_provider.credential.llm import OpenAILLMModelCredential
from models_provider.impl.volcanic_engine_model_provider.credential.bigModel_stt import (
    VolcanicEngineBigModelSTTModelCredential,
)
from models_provider.impl.volcanic_engine_model_provider.credential.embedding import VolcanicEmbeddingCredential
from models_provider.impl.volcanic_engine_model_provider.credential.image import VolcanicEngineImageModelCredential
from models_provider.impl.volcanic_engine_model_provider.credential.one_sentence_stt import (
    VolcanicEngineOneSentenceSTTModelCredential,
)
from models_provider.impl.volcanic_engine_model_provider.credential.realtime_stt import (
    VolcanicEngineRealtimeSTTModelCredential,
)
from models_provider.impl.volcanic_engine_model_provider.credential.stt import VolcanicEngineSTTModelCredential
from models_provider.impl.volcanic_engine_model_provider.credential.tti import VolcanicEngineTTIModelCredential
from models_provider.impl.volcanic_engine_model_provider.credential.tts import VolcanicEngineTTSModelCredential
from models_provider.impl.volcanic_engine_model_provider.credential.ttv import VolcanicEngineTTVModelCredential
from models_provider.impl.volcanic_engine_model_provider.model.bigModel_stt import VolcanicEngineBigModelSpeechToText
from models_provider.impl.volcanic_engine_model_provider.model.embedding import VolcanicEngineEmbeddingModel
from models_provider.impl.volcanic_engine_model_provider.model.image import VolcanicEngineImage
from models_provider.impl.volcanic_engine_model_provider.model.llm import VolcanicEngineChatModel
from models_provider.impl.volcanic_engine_model_provider.model.one_sentence_stt import (
    VolcanicEngineOneSentenceSpeechToText,
)
from models_provider.impl.volcanic_engine_model_provider.model.realtime_stt import VolcanicEngineRealtimeSpeechToText
from models_provider.impl.volcanic_engine_model_provider.model.stt import VolcanicEngineSpeechToText
from models_provider.impl.volcanic_engine_model_provider.model.tti import VolcanicEngineTextToImage
from models_provider.impl.volcanic_engine_model_provider.model.tts import VolcanicEngineTextToSpeech

from maxkb.conf import PROJECT_DIR
from django.utils.translation import gettext as _

from models_provider.impl.volcanic_engine_model_provider.model.ttv import GenerationVideoModel

volcanic_engine_llm_model_credential = OpenAILLMModelCredential()
volcanic_engine_stt_model_credential = VolcanicEngineSTTModelCredential()
volcanic_engine_big_stt_model_credential = VolcanicEngineBigModelSTTModelCredential()
volcanic_engine_one_sentence_stt_model_credential = VolcanicEngineOneSentenceSTTModelCredential()
volcanic_engine_realtime_stt_model_credential = VolcanicEngineRealtimeSTTModelCredential()
volcanic_engine_tts_model_credential = VolcanicEngineTTSModelCredential()
volcanic_engine_image_model_credential = VolcanicEngineImageModelCredential()
volcanic_engine_tti_model_credential = VolcanicEngineTTIModelCredential()

model_info_list = [
    ModelInfo(
        "ep-xxxxxxxxxx-yyyy",
        _(
            "The user goes to the model inference page of Volcano Ark to create an inference access point. Here, you need to enter ep-xxxxxxxxxx-yyyy to call it."
        ),
        ModelTypeConst.LLM,
        volcanic_engine_llm_model_credential,
        VolcanicEngineChatModel,
    ),
    ModelInfo(
        "ep-xxxxxxxxxx-yyyy",
        _(
            "The user goes to the model inference page of Volcano Ark to create an inference access point. Here, you need to enter ep-xxxxxxxxxx-yyyy to call it."
        ),
        ModelTypeConst.IMAGE,
        volcanic_engine_image_model_credential,
        VolcanicEngineImage,
    ),
    ModelInfo(
        "doubao-seedream-3-0-t2i-250415",
        _(""),
        ModelTypeConst.TTI,
        volcanic_engine_tti_model_credential,
        VolcanicEngineTextToImage,
    ),
]

model_info_stt_list = [
    ModelInfo(
        "bigmodel-nostream",
        _("One-sentence transcription"),
        ModelTypeConst.STT,
        volcanic_engine_one_sentence_stt_model_credential,
        VolcanicEngineOneSentenceSpeechToText,
    ),
    ModelInfo(
        "seed-asr-realtime-2.0",
        _("Real-time transcription"),
        ModelTypeConst.STT,
        volcanic_engine_realtime_stt_model_credential,
        VolcanicEngineRealtimeSpeechToText,
    ),
    ModelInfo(
        "bigmodel",
        _("Recording file transcription"),
        ModelTypeConst.STT,
        volcanic_engine_big_stt_model_credential,
        VolcanicEngineBigModelSpeechToText,
    ),
    ModelInfo(
        "asr",
        "",
        ModelTypeConst.STT,
        volcanic_engine_stt_model_credential,
        VolcanicEngineSpeechToText,
    ),
]

# TTS 的模型ID 即接口的 resource id
model_info_tts_list = [
    ModelInfo(
        "seed-tts-2.0",
        _(""),
        ModelTypeConst.TTS,
        volcanic_engine_tts_model_credential,
        VolcanicEngineTextToSpeech,
    ),
    ModelInfo(
        "seed-icl-2.0",
        _(""),
        ModelTypeConst.TTS,
        volcanic_engine_tts_model_credential,
        VolcanicEngineTextToSpeech,
    ),
]

open_ai_embedding_credential = VolcanicEmbeddingCredential()
model_info_embedding_list = [
    ModelInfo(
        "ep-xxxxxxxxxx-yyyy",
        _(
            "The user goes to the model inference page of Volcano Ark to create an inference access point. Here, you need to enter ep-xxxxxxxxxx-yyyy to call it."
        ),
        ModelTypeConst.EMBEDDING,
        open_ai_embedding_credential,
        VolcanicEngineEmbeddingModel,
    )
]
ttv_credential = VolcanicEngineTTVModelCredential()
model_info_ttv_list = [
    ModelInfo("doubao-seedance-1-0-pro-250528", _(""), ModelTypeConst.TTV, ttv_credential, GenerationVideoModel),
    ModelInfo("doubao-seedance-1-0-lite-t2v-250428", _(""), ModelTypeConst.TTV, ttv_credential, GenerationVideoModel),
    ModelInfo("wan2-1-14b-t2v-250225", _(""), ModelTypeConst.TTV, ttv_credential, GenerationVideoModel),
]
model_info_itv_list = [
    ModelInfo("doubao-seedance-1-0-pro-250528", _(""), ModelTypeConst.ITV, ttv_credential, GenerationVideoModel),
    ModelInfo("doubao-seedance-1-0-lite-i2v-250428", _(""), ModelTypeConst.ITV, ttv_credential, GenerationVideoModel),
    ModelInfo("wan2-1-14b-i2v-250225", _(""), ModelTypeConst.ITV, ttv_credential, GenerationVideoModel),
    ModelInfo("wan2-1-14b-flf2v-250417", _(""), ModelTypeConst.ITV, ttv_credential, GenerationVideoModel),
]

model_info_manage = (
    ModelInfoManage.builder()
    .append_model_info_list(model_info_list)
    .append_default_model_info(model_info_list[0])
    .append_default_model_info(model_info_list[1])
    .append_default_model_info(model_info_list[2])
    .append_model_info_list(model_info_stt_list)
    .append_default_model_info(model_info_stt_list[1])
    .append_model_info_list(model_info_tts_list)
    .append_default_model_info(model_info_tts_list[0])
    .append_model_info_list(model_info_embedding_list)
    .append_default_model_info(model_info_embedding_list[0])
    .append_model_info_list(model_info_ttv_list)
    .append_default_model_info(model_info_ttv_list[0])
    .append_model_info_list(model_info_itv_list)
    .append_default_model_info(model_info_itv_list[0])
    .build()
)


class VolcanicEngineModelProvider(IModelProvider):
    def get_model_info_manage(self):
        return model_info_manage

    def classify_dynamic_item(self, item):
        """火山引擎 Ark 的 /models 把各模态放在 modalities 嵌套字段里，并带权威的
        domain 字段（VLM/ImageGeneration/VideoGeneration/Embedding 等）。这里按官方
        domain 精确判型，避免视频、向量、3D、路由模型被误判成视觉模型；无 domain
        或不认识的 domain 时归一化嵌套 modalities 后走基类兜底。"""
        if not isinstance(item, dict):
            return super().classify_dynamic_item(item)
        if not (item.get("input_modalities") or item.get("output_modalities")):
            modalities = item.get("modalities") or {}
            if isinstance(modalities, dict) and (
                modalities.get("input_modalities") or modalities.get("output_modalities")
            ):
                item = {
                    **item,
                    "input_modalities": modalities.get("input_modalities") or [],
                    "output_modalities": modalities.get("output_modalities") or [],
                }
        domain = str(item.get("domain") or "").lower()
        if domain == "imagegeneration":
            return ModelTypeConst.TTI
        if domain == "embedding":
            return ModelTypeConst.EMBEDDING
        if domain == "videogeneration":
            model_id = str(item.get("id") or "").lower()
            if "i2v" in model_id and "t2v" not in model_id:
                return ModelTypeConst.ITV
            return ModelTypeConst.TTV
        if domain == "3dgeneration":
            # MaxKB 暂不支持 3D 生成，跳过，避免被当成视觉模型。
            return None
        if domain in ("vlm", "llm", "router"):
            input_modalities = {str(m).lower() for m in (item.get("input_modalities") or [])}
            if domain == "router" or "image" not in input_modalities:
                return ModelTypeConst.LLM
            return ModelTypeConst.IMAGE
        return super().classify_dynamic_item(item)

    def get_model_credential(self, model_type, model_name):
        model_credential = super().get_model_credential(model_type, model_name)
        # 火山引擎 Ark 统一走 v3 地址；LLM 复用 OpenAI 凭证类，需为实例单独设置，
        # 避免覆写共享凭证类的 default_value 影响到其它 provider。
        if model_type == "LLM" and hasattr(model_credential, "api_base"):
            model_credential.api_base = copy.copy(model_credential.api_base)
            model_credential.api_base.default_value = "https://ark.cn-beijing.volces.com/api/v3"
        return model_credential

    def get_model_provide_info(self):
        return ModelProvideInfo(
            provider="model_volcanic_engine_provider",
            name=_("volcano engine"),
            icon=get_file_content(
                os.path.join(
                    PROJECT_DIR,
                    "apps",
                    "models_provider",
                    "impl",
                    "volcanic_engine_model_provider",
                    "icon",
                    "volcanic_engine_icon_svg",
                )
            ),
        )
