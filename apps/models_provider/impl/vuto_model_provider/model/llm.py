# coding=utf-8
"""
@project: maxkb
@file: llm.py
@desc: Vuto 2 chat model (OpenAI compatible, multimodal)
"""

from typing import Dict

from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.base_chat_open_ai import BaseChatOpenAI

VUTO_DEFAULT_API_BASE = "https://vuto.ai/v2"


class VutoChatModel(MaxKBBaseModel, BaseChatOpenAI):
    @staticmethod
    def is_cache_model():
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        optional_params = MaxKBBaseModel.filter_optional_params(model_kwargs)

        vuto_chat_open_ai = VutoChatModel(
            model=model_name,
            openai_api_base=model_credential.get("api_base") or VUTO_DEFAULT_API_BASE,
            openai_api_key=model_credential.get("api_key"),
            **optional_params,
        )
        return vuto_chat_open_ai
