# coding=utf-8
from typing import Any, Dict

from django.utils.translation import gettext, gettext_lazy as _

from common import forms
from common.exception.app_exception import AppApiException
from common.forms import BaseForm, PasswordInputField, TooltipLabel
from common.utils.logger import maxkb_logger
from models_provider.base_model_provider import BaseModelCredential, ValidCode
from models_provider.impl.ainestra_model_provider.utils import (
    DEFAULT_AINESTRA_API_BASE,
    is_valid_http_url,
)


class AinestraTTVModelParams(BaseForm):
    resolution = forms.SingleSelect(
        TooltipLabel(_("Resolution"), _("Output video resolution.")),
        required=True,
        default_value="720p",
        option_list=[{"value": v, "label": v} for v in ("480p", "720p", "1080p")],
        text_field="label",
        value_field="value",
    )

    duration = forms.SliderField(
        TooltipLabel(_("Duration"), _("Video duration in seconds.")),
        4,
        15,
        1,
        0,
        required=True,
        default_value=5,
    )

    aspect_ratio = forms.SingleSelect(
        TooltipLabel(_("Aspect ratio"), _("Output video aspect ratio.")),
        required=False,
        default_value="16:9",
        option_list=[{"value": v, "label": v} for v in ("16:9", "9:16", "1:1", "4:3", "3:4")],
        text_field="label",
        value_field="value",
    )


class AinestraTextToVideoModelCredential(BaseForm, BaseModelCredential):
    api_base = forms.TextInputField("API URL", required=True, default_value=DEFAULT_AINESTRA_API_BASE)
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

        for key in ("api_base", "api_key"):
            if not str(model_credential.get(key) or "").strip():
                if raise_exception:
                    raise AppApiException(ValidCode.valid_error.value, gettext("{key} is required").format(key=key))
                return False

        if not is_valid_http_url(str(model_credential.get("api_base") or "")):
            if raise_exception:
                raise AppApiException(
                    ValidCode.valid_error.value, gettext("API URL must start with http:// or https://")
                )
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

    def get_model_params_setting_form(self, model_name: str):
        return AinestraTTVModelParams()
