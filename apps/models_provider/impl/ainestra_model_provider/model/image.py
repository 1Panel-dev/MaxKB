# coding=utf-8
from typing import Dict

from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.ainestra_model_provider.utils import normalize_ainestra_api_base
from models_provider.impl.base_chat_open_ai import BaseChatOpenAI


class AinestraImage(MaxKBBaseModel, BaseChatOpenAI):
    @staticmethod
    def is_cache_model():
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        optional_params = MaxKBBaseModel.filter_optional_params(model_kwargs)
        api_base = normalize_ainestra_api_base(model_credential.get("api_base"))
        api_key = str(model_credential.get("api_key") or "").strip()
        return AinestraImage(
            model_name=model_name,
            openai_api_base=api_base,
            openai_api_key=api_key,
            streaming=True,
            stream_usage=True,
            **optional_params,
        )
