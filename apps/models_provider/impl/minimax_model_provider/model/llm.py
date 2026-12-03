# coding=utf-8
from typing import Dict

from langchain_core.messages import AIMessage

from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.base_chat_open_ai import BaseChatOpenAI


class MiniMaxChatModel(MaxKBBaseModel, BaseChatOpenAI):

    @staticmethod
    def is_cache_model():
        return False

    @classmethod
    def new_instance(cls, model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        optional_params = MaxKBBaseModel.filter_optional_params(model_kwargs)
        extra_body = optional_params.get('extra_body', {})
        if not isinstance(extra_body, dict):
            extra_body = {}
        if 'reasoning_split' not in extra_body:
            extra_body['reasoning_split'] = True
        optional_params['extra_body'] = extra_body
        return cls(
            model=model_name,
            openai_api_base=model_credential.get('api_base') or 'https://api.minimaxi.com/v1',
            openai_api_key=model_credential.get('api_key'),
            **optional_params,
        )


class MiniMaxM4ChatModel(MiniMaxChatModel):
    def _create_chat_result(self, response, generation_info=None):
        result = super()._create_chat_result(response, generation_info)
        # ChatOpenAI drops provider-specific fields when constructing an AIMessage.
        choices = response['choices'] if isinstance(response, dict) else response.choices
        for generation, choice in zip(result.generations, choices):
            if isinstance(choice, dict):
                reasoning = choice['message'].get('reasoning_content')
            else:
                reasoning = getattr(choice.message, 'reasoning_content', None)
            if isinstance(reasoning, str):
                generation.message.additional_kwargs['reasoning_content'] = reasoning
        return result

    def _get_request_payload(self, input_, *, stop=None, **kwargs):
        messages = self._convert_input(input_).to_messages()
        payload = super()._get_request_payload(messages, stop=stop, **kwargs)
        for message, entry in zip(messages, payload.get('messages', [])):
            if isinstance(message, AIMessage) and 'reasoning_content' in message.additional_kwargs:
                entry['reasoning_content'] = message.additional_kwargs['reasoning_content']
        return payload
