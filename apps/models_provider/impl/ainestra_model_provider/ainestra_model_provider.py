# coding=utf-8
import os

from common.utils.common import get_file_content
from maxkb.conf import PROJECT_DIR
from models_provider.base_model_provider import (
    IModelProvider,
    ModelInfo,
    ModelInfoManage,
    ModelProvideInfo,
    ModelTypeConst,
)
from models_provider.impl.ainestra_model_provider.credential.image import AinestraImageModelCredential
from models_provider.impl.ainestra_model_provider.credential.llm import AinestraLLMModelCredential
from models_provider.impl.ainestra_model_provider.credential.tti import AinestraTextToImageModelCredential
from models_provider.impl.ainestra_model_provider.credential.ttv import AinestraTextToVideoModelCredential
from models_provider.impl.ainestra_model_provider.model.image import AinestraImage
from models_provider.impl.ainestra_model_provider.model.llm import AinestraChatModel
from models_provider.impl.ainestra_model_provider.model.tti import AinestraTextToImage
from models_provider.impl.ainestra_model_provider.model.ttv import AinestraGenerationVideo
from models_provider.impl.ainestra_model_provider.utils import (
    DEFAULT_AINESTRA_API_BASE,
    strip_route_slug,
)

ainestra_llm_credential = AinestraLLMModelCredential()
ainestra_image_credential = AinestraImageModelCredential()
ainestra_tti_credential = AinestraTextToImageModelCredential()
ainestra_ttv_credential = AinestraTextToVideoModelCredential()

model_info_list = [
    ModelInfo("claude-opus-5-6", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("claude-sonnet-5-6", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("gpt-6.3-astra", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("gpt-6.2-sol", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("gemini-4-carbon", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("gemini-3.8-flash", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("deepseek-v4-pro", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("deepseek-v4.1-flash", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("glm-5.3-flash", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("kimi-k3", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("qwen-3.8-max", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
    ModelInfo("minimax-m3", "", ModelTypeConst.LLM, ainestra_llm_credential, AinestraChatModel),
]

model_info_image_list = [
    ModelInfo("claude-sonnet-5-6", "", ModelTypeConst.IMAGE, ainestra_image_credential, AinestraImage),
    ModelInfo("gpt-6.3-astra", "", ModelTypeConst.IMAGE, ainestra_image_credential, AinestraImage),
    ModelInfo("gemini-4-carbon", "", ModelTypeConst.IMAGE, ainestra_image_credential, AinestraImage),
    ModelInfo("gemini-3.8-flash", "", ModelTypeConst.IMAGE, ainestra_image_credential, AinestraImage),
]

model_info_tti_list = [
    ModelInfo("gpt-image-2.6-sunburst", "", ModelTypeConst.TTI, ainestra_tti_credential, AinestraTextToImage),
    ModelInfo("gpt-image-2.6-flare", "", ModelTypeConst.TTI, ainestra_tti_credential, AinestraTextToImage),
    ModelInfo("gemini-nano-banana-3", "", ModelTypeConst.TTI, ainestra_tti_credential, AinestraTextToImage),
    ModelInfo("seedream-5.5", "", ModelTypeConst.TTI, ainestra_tti_credential, AinestraTextToImage),
    ModelInfo("grok-imagine-2.0", "", ModelTypeConst.TTI, ainestra_tti_credential, AinestraTextToImage),
]

model_info_ttv_list = [
    ModelInfo("seedance-2.0-mini-720p", "", ModelTypeConst.TTV, ainestra_ttv_credential, AinestraGenerationVideo),
    ModelInfo("Veo-3.1-lite-1080P", "", ModelTypeConst.TTV, ainestra_ttv_credential, AinestraGenerationVideo),
    ModelInfo("kling-v3-pro", "", ModelTypeConst.TTV, ainestra_ttv_credential, AinestraGenerationVideo),
    ModelInfo("minimax-h3-O", "", ModelTypeConst.TTV, ainestra_ttv_credential, AinestraGenerationVideo),
]

model_info_manage = (
    ModelInfoManage.builder()
    .append_model_info_list(model_info_list)
    .append_default_model_info(model_info_list[1])
    .append_model_info_list(model_info_image_list)
    .append_default_model_info(model_info_image_list[0])
    .append_model_info_list(model_info_tti_list)
    .append_default_model_info(model_info_tti_list[0])
    .append_model_info_list(model_info_ttv_list)
    .append_default_model_info(model_info_ttv_list[0])
    .build()
)

_UNSUPPORTED_MEDIA_TOKENS = (
    "suno-",
    "flowmusic",
    "minimax-music",
    "tripo-",
    "hitem3d",
    "trellis",
    "embed",
    "rerank",
    "whisper",
    "transcribe",
    "tts",
    "speech",
    "cosyvoice",
)
_TTI_TOKENS = ("gpt-image", "seedream", "nano-banana", "grok-imagine", "dall-e", "flux", "imagen", "sdxl")
_TTV_TOKENS = ("seedance", "veo-", "kling-", "minimax-h3", "sora", "t2v", "video")


class AinestraModelProvider(IModelProvider):
    dynamic_default_api_base = DEFAULT_AINESTRA_API_BASE

    def get_model_info_manage(self):
        return model_info_manage

    def get_model_provide_info(self):
        return ModelProvideInfo(
            provider="model_ainestra_provider",
            name="Ainestra Cloud",
            icon=get_file_content(
                os.path.join(
                    PROJECT_DIR,
                    "apps",
                    "models_provider",
                    "impl",
                    "ainestra_model_provider",
                    "icon",
                    "ainestra_icon_svg",
                )
            ),
        )

    def classify_dynamic_item(self, item):
        model_id = str(item.get("id") or "")
        support_apis = {str(api).strip().lower() for api in (item.get("support_apis") or []) if api}
        if support_apis:
            if any("/music" in api or "/3d" in api for api in support_apis) and not any(
                k in api for api in support_apis for k in ("/chat/completions", "/responses", "/messages")
            ):
                return None
            if any("/videos" in api for api in support_apis) and not any(
                k in api for api in support_apis for k in ("/chat/completions", "/responses", "/messages")
            ):
                return ModelTypeConst.TTV
            if any("/images" in api for api in support_apis) and not any(
                k in api for api in support_apis for k in ("/chat/completions", "/responses", "/messages")
            ):
                return ModelTypeConst.TTI

        model_type = str(item.get("type") or "").strip().lower()
        if model_type in ("music", "audio", "3d", "mesh", "embedding", "embeddings", "rerank", "tts", "stt"):
            return None
        if model_type in ("video", "text2video"):
            return ModelTypeConst.TTV
        if model_type in ("image", "text2image", "image2image"):
            return ModelTypeConst.TTI

        architecture = item.get("architecture")
        modalities = architecture if isinstance(architecture, dict) else {}
        input_modalities = {
            str(m).lower() for m in (modalities.get("input_modalities") or item.get("input_modalities") or [])
        }
        output_modalities = {
            str(m).lower() for m in (modalities.get("output_modalities") or item.get("output_modalities") or [])
        }
        if "video" in output_modalities:
            return ModelTypeConst.TTV
        if "image" in output_modalities:
            return ModelTypeConst.TTI
        if "audio" in output_modalities or "3d" in output_modalities:
            return None
        if "image" in input_modalities:
            return ModelTypeConst.IMAGE
        if model_type == "chat" or any(
            k in api for api in support_apis for k in ("/chat/completions", "/responses", "/messages")
        ):
            return ModelTypeConst.LLM

        return self.classify_dynamic_model(model_id)

    @staticmethod
    def classify_dynamic_model(model_id):
        bare = strip_route_slug(model_id).lower()
        if any(token in bare for token in _UNSUPPORTED_MEDIA_TOKENS):
            return None
        if any(token in bare for token in _TTV_TOKENS):
            return ModelTypeConst.TTV
        if any(token in bare for token in _TTI_TOKENS):
            return ModelTypeConst.TTI
        return ModelTypeConst.LLM
