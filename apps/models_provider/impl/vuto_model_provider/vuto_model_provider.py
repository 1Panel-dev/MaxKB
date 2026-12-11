# coding=utf-8
"""
@project: maxkb
@file: vuto_model_provider.py
@desc: Vuto 2 provider (OpenAI compatible chat and vision)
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
from models_provider.impl.vuto_model_provider.credential.llm import VutoLLMModelCredential
from models_provider.impl.vuto_model_provider.model.llm import VutoChatModel
from maxkb.conf import PROJECT_DIR

vuto_llm_model_credential = VutoLLMModelCredential()

vuto_2 = ModelInfo("vuto-2", "", ModelTypeConst.LLM, vuto_llm_model_credential, VutoChatModel)

model_info_manage = (
    ModelInfoManage.builder()
    .append_model_info(vuto_2)
    .append_default_model_info(vuto_2)
    .build()
)


class VutoModelProvider(IModelProvider):
    def get_model_info_manage(self):
        return model_info_manage

    def get_model_provide_info(self):
        return ModelProvideInfo(
            provider="model_vuto_provider",
            name="Vuto",
            icon=get_file_content(
                os.path.join(
                    PROJECT_DIR, "apps", "models_provider", "impl", "vuto_model_provider", "icon", "vuto_icon_svg"
                )
            ),
        )
