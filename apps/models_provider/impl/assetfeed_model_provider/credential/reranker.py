# coding=utf-8
"""
    @project: MaxKB
    @file： reranker.py
    @desc: AssetFeed reranker credential
"""
from typing import Dict

from django.utils.translation import gettext as _
from langchain_core.documents import Document

from common import forms
from common.exception.app_exception import AppApiException
from common.forms import BaseForm, TooltipLabel
from common.utils.logger import maxkb_logger
from models_provider.base_model_provider import BaseModelCredential, ValidCode


class AssetFeedRerankerModelParams(BaseForm):
    top_n = forms.SliderField(TooltipLabel(_('Top N'),
                                           _('Number of top documents to return after reranking')),
                              required=True, default_value=3,
                              _min=1,
                              _max=100,
                              _step=1,
                              precision=0)


class AssetFeedRerankerCredential(BaseForm, BaseModelCredential):

    def is_valid(self, model_type: str, model_name, model_credential: Dict[str, object], model_params, provider,
                 raise_exception=False):
        if not model_type == 'RERANKER':
            raise AppApiException(ValidCode.valid_error.value,
                                  _('{model_type} Model type is not supported').format(model_type=model_type))
        if 'api_key' not in model_credential:
            if raise_exception:
                raise AppApiException(ValidCode.valid_error.value, _('{key}  is required').format(key='api_key'))
            return False
        try:
            model = provider.get_model(model_type, model_name, model_credential)
            model.compress_documents([Document(page_content=_('Hello'))], _('Hello'))
        except Exception as e:
            maxkb_logger.error('Model verification failed: %s', type(e).__name__)
            if isinstance(e, AppApiException):
                raise e
            if raise_exception:
                raise AppApiException(ValidCode.valid_error.value,
                                      _('Verification failed, please check whether the parameters are correct: {error}').format(
                                          error=type(e).__name__)) from None
            return False
        return True

    def encryption_dict(self, model: Dict[str, object]):
        return {**model, 'api_key': super().encryption(model.get('api_key', ''))}

    api_key = forms.PasswordInputField('API Key', required=True)

    def get_model_params_setting_form(self, model_name: str) -> AssetFeedRerankerModelParams:
        return AssetFeedRerankerModelParams()
