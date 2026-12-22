# coding=utf-8
from typing import Any, Dict

from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from common import forms
from common.exception.app_exception import AppApiException
from common.forms import BaseForm, PasswordInputField
from common.utils.logger import maxkb_logger
from models_provider.base_model_provider import BaseModelCredential, ValidCode
from models_provider.impl.imagineart_model_provider.model.client import DEFAULT_API_BASE


class ImagineArtCredential(BaseForm, BaseModelCredential):
    api_base = forms.TextInputField("API URL", required=True, default_value=DEFAULT_API_BASE)
    api_key = PasswordInputField("API Key", required=True)

    def is_valid(
        self,
        model_type: str,
        model_name: str,
        model_credential: Dict[str, Any],
        model_params: Dict[str, Any],
        provider,
        raise_exception: bool = False,
    ) -> bool:
        model_type_list = provider.get_model_type_list()
        if not any(mt.get("value") == model_type for mt in model_type_list):
            raise AppApiException(
                ValidCode.valid_error.value,
                gettext("{model_type} Model type is not supported").format(model_type=model_type),
            )
        for key in ("api_key", "api_base"):
            if key not in model_credential:
                if raise_exception:
                    raise AppApiException(ValidCode.valid_error.value, gettext("{key} is required").format(key=key))
                return False
        try:
            model = provider.get_model(model_type, model_name, model_credential, **model_params)
            model.check_auth()
        except Exception as e:
            maxkb_logger.error(f"Exception: {e}", exc_info=True)
            if isinstance(e, AppApiException):
                raise e
            if raise_exception:
                raise AppApiException(ValidCode.valid_error.value, str(e))
            return False
        return True

    def encryption_dict(self, model: Dict[str, object]) -> Dict[str, object]:
        return {**model, "api_key": super().encryption(model.get("api_key", ""))}
