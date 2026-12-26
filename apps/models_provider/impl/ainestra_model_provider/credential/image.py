# coding=utf-8
from typing import Dict

from django.utils.translation import gettext, gettext_lazy as _
from langchain_core.messages import HumanMessage

from common import forms
from common.exception.app_exception import AppApiException
from common.forms import BaseForm, TooltipLabel
from common.utils.logger import maxkb_logger
from models_provider.base_model_provider import BaseModelCredential, ValidCode
from models_provider.impl.ainestra_model_provider.utils import (
    DEFAULT_AINESTRA_API_BASE,
    is_valid_http_url,
)


class AinestraImageModelParams(BaseForm):
    temperature = forms.SliderField(
        TooltipLabel(
            _("Temperature"),
            _("Higher values make the output more random, while lower values make it more focused and deterministic"),
        ),
        required=True,
        default_value=0.7,
        _min=0.0,
        _max=2.0,
        _step=0.01,
        precision=2,
    )

    max_tokens = forms.SliderField(
        TooltipLabel(
            _("Output the maximum Tokens"),
            _("Specify the maximum number of tokens that the model can generate"),
        ),
        required=True,
        default_value=8192,
        _min=1,
        _max=100000,
        _step=1,
        precision=0,
    )


class AinestraImageModelCredential(BaseForm, BaseModelCredential):
    api_base = forms.TextInputField("API URL", required=True, default_value=DEFAULT_AINESTRA_API_BASE)
    api_key = forms.PasswordInputField("API Key", required=True)

    def is_valid(
        self,
        model_type: str,
        model_name,
        model_credential: Dict[str, object],
        model_params,
        provider,
        raise_exception=False,
    ):
        model_type_list = provider.get_model_type_list()
        if not any(mt.get("value") == model_type for mt in model_type_list):
            raise AppApiException(
                ValidCode.valid_error.value,
                gettext("{model_type} Model type is not supported").format(model_type=model_type),
            )

        for key in ("api_base", "api_key"):
            if not str(model_credential.get(key) or "").strip():
                if raise_exception:
                    raise AppApiException(ValidCode.valid_error.value, gettext("{key}  is required").format(key=key))
                return False

        if not is_valid_http_url(str(model_credential.get("api_base") or "")):
            if raise_exception:
                raise AppApiException(
                    ValidCode.valid_error.value, gettext("API URL must start with http:// or https://")
                )
            return False

        try:
            model = provider.get_model(model_type, model_name, model_credential, **{**model_params, "max_tokens": 1})
            res = model.stream([HumanMessage(content=[{"type": "text", "text": gettext("Hello")}])])
            for _chunk in res:
                break
        except Exception as e:
            maxkb_logger.error(f"Exception: {e}", exc_info=True)
            if isinstance(e, AppApiException):
                raise e
            if raise_exception:
                raise AppApiException(ValidCode.valid_error.value, str(e))
            return False
        return True

    def encryption_dict(self, model: Dict[str, object]):
        return {**model, "api_key": super().encryption(model.get("api_key", ""))}

    def get_model_params_setting_form(self, model_name):
        return AinestraImageModelParams()
