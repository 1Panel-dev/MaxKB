# coding=utf-8
from django.utils.translation import gettext_lazy as _

from common import forms
from common.forms import BaseForm, TooltipLabel
from models_provider.impl.imagineart_model_provider.credential.base import ImagineArtCredential

# Aspect ratios imagineart-2.0 declares in GET /v1/models.
IMAGE_ASPECT_RATIOS = ["1:1", "9:16", "16:9", "4:3", "3:4", "2:3", "3:2", "21:9", "4:5", "5:4"]


class ImagineArtImageParams(BaseForm):
    aspect_ratio = forms.SingleSelect(
        TooltipLabel(_("Aspect ratio"), _("Output image aspect ratio.")),
        required=True,
        default_value="1:1",
        option_list=[{"value": value, "label": value} for value in IMAGE_ASPECT_RATIOS],
        text_field="label",
        value_field="value",
    )


class ImagineArtTextToImageCredential(ImagineArtCredential):
    # BaseForm collects fields from the concrete class only, so the
    # credential fields are redeclared here (same as other providers).
    api_base = forms.TextInputField("API URL", required=True, default_value="https://api.imagine.art/v1")
    api_key = forms.PasswordInputField("API Key", required=True)

    def get_model_params_setting_form(self, model_name: str):
        return ImagineArtImageParams()
