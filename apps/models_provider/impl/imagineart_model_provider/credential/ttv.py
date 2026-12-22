# coding=utf-8
from django.utils.translation import gettext_lazy as _

from common import forms
from common.forms import BaseForm, SliderField, TooltipLabel
from common.forms.switch_field import SwitchField
from models_provider.impl.imagineart_model_provider.credential.base import ImagineArtCredential

# Aspect ratios and resolutions happy-wan / happy-wan-frames declare in
# GET /v1/models.
VIDEO_ASPECT_RATIOS = ["16:9", "4:3", "1:1", "3:4", "9:16", "21:9", "adaptive"]
VIDEO_RESOLUTIONS = ["480P", "720P", "1080P"]


class ImagineArtVideoParams(BaseForm):
    aspect_ratio = forms.SingleSelect(
        TooltipLabel(_("Aspect ratio"), _("Output video aspect ratio.")),
        required=True,
        default_value="16:9",
        option_list=[{"value": value, "label": value} for value in VIDEO_ASPECT_RATIOS],
        text_field="label",
        value_field="value",
    )

    resolution = forms.SingleSelect(
        TooltipLabel(_("Resolution"), _("Output video resolution.")),
        required=True,
        default_value="720P",
        option_list=[{"value": value, "label": value} for value in VIDEO_RESOLUTIONS],
        text_field="label",
        value_field="value",
    )

    duration = SliderField(
        TooltipLabel(_("Duration"), _("Video duration in seconds.")),
        required=True,
        default_value=5,
        _min=3,
        _max=15,
        _step=1,
        precision=0,
    )

    generate_audio = SwitchField(
        TooltipLabel(_("Generate audio"), _("Whether to generate audio for the video.")),
        attrs={"active-value": True, "inactive-value": False},
        default_value=False,
    )


class ImagineArtVideoCredential(ImagineArtCredential):
    # BaseForm collects fields from the concrete class only, so the
    # credential fields are redeclared here (same as other providers).
    api_base = forms.TextInputField("API URL", required=True, default_value="https://api.imagine.art/v1")
    api_key = forms.PasswordInputField("API Key", required=True)

    def get_model_params_setting_form(self, model_name: str):
        return ImagineArtVideoParams()
