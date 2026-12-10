
from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.base_chat_open_ai import BaseChatOpenAI
from models_provider.impl.inference_net_model_provider.credential.llm import DEFAULT_API_BASE


class InferenceNetChatModel(MaxKBBaseModel, BaseChatOpenAI):
    @staticmethod
    def is_cache_model():
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: dict[str, object], **model_kwargs):
        optional_params = MaxKBBaseModel.filter_optional_params(model_kwargs)
        return InferenceNetChatModel(
            model=model_name,
            openai_api_base=model_credential.get("api_base") or DEFAULT_API_BASE,
            openai_api_key=model_credential.get("api_key"),
            **optional_params,
        )
