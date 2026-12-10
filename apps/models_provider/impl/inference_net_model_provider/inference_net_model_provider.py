import os

from common.utils.common import get_file_content
from django.utils.translation import gettext_lazy as _
from maxkb.conf import PROJECT_DIR
from models_provider.base_model_provider import (
    IModelProvider,
    ModelInfo,
    ModelInfoManage,
    ModelProvideInfo,
    ModelTypeConst,
)
from models_provider.impl.inference_net_model_provider.credential.llm import InferenceNetLLMModelCredential
from models_provider.impl.inference_net_model_provider.model.llm import InferenceNetChatModel

inference_net_llm_model_credential = InferenceNetLLMModelCredential()

model_info_list = [
    ModelInfo("deepseek-v4.1-flash-1017", _(""), ModelTypeConst.LLM, inference_net_llm_model_credential, InferenceNetChatModel),
    ModelInfo("deepseek-v4.1-flash-1017-cyber", _(""), ModelTypeConst.LLM, inference_net_llm_model_credential, InferenceNetChatModel),
    ModelInfo("glm-5.3", _(""), ModelTypeConst.LLM, inference_net_llm_model_credential, InferenceNetChatModel),
    ModelInfo("glm-5.3-flash", _(""), ModelTypeConst.LLM, inference_net_llm_model_credential, InferenceNetChatModel),
    ModelInfo("moonshotai/kimi-k3.1-pro", _(""), ModelTypeConst.LLM, inference_net_llm_model_credential, InferenceNetChatModel),
    ModelInfo("kimi-k3.1-pro-cyber", _(""), ModelTypeConst.LLM, inference_net_llm_model_credential, InferenceNetChatModel),
    ModelInfo("inference-net/schematron-v2-turbo", _(""), ModelTypeConst.LLM, inference_net_llm_model_credential, InferenceNetChatModel),
]

model_info_manage = (
    ModelInfoManage.builder()
    .append_model_info_list(model_info_list)
    .append_default_model_info(model_info_list[0])
    .build()
)


class InferenceNetModelProvider(IModelProvider):
    def get_model_info_manage(self):
        return model_info_manage

    def get_model_provide_info(self):
        return ModelProvideInfo(
            provider="model_inference_net_provider",
            name="Inference.net",
            icon=get_file_content(
                os.path.join(
                    PROJECT_DIR,
                    "apps",
                    "models_provider",
                    "impl",
                    "inference_net_model_provider",
                    "icon",
                    "inference_net_icon_svg",
                )
            ),
        )
