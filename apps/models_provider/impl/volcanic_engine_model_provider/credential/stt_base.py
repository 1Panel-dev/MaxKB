# coding=utf-8
from typing import Dict

from django.utils.translation import gettext as _

from common.exception.app_exception import AppApiException
from common.forms import BaseForm
from common.utils.logger import maxkb_logger
from models_provider.base_model_provider import BaseModelCredential, ValidCode


class VolcanicEngineV3STTModelCredential(BaseForm, BaseModelCredential):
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
        if not any(item.get("value") == model_type for item in model_type_list):
            raise AppApiException(
                ValidCode.valid_error.value,
                _("{model_type} Model type is not supported").format(model_type=model_type),
            )

        for key in ("volcanic_api_url", "volcanic_token"):
            if key not in model_credential:
                if raise_exception:
                    raise AppApiException(ValidCode.valid_error.value, _("{key} is required").format(key=key))
                return False

        try:
            model = provider.get_model(model_type, model_name, model_credential, **model_params)
            model.check_auth()
        except Exception as exc:
            maxkb_logger.error(f"Exception: {exc}", exc_info=True)
            if isinstance(exc, AppApiException):
                raise
            if raise_exception:
                raise AppApiException(ValidCode.valid_error.value, str(exc)) from exc
            return False
        return True

    def encryption_dict(self, model: Dict[str, object]):
        return {**model, "volcanic_token": self.encryption(model.get("volcanic_token", ""))}
