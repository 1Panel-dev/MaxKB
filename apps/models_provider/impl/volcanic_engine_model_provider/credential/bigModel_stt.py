# coding=utf-8
from django.utils.translation import gettext as _

from common import forms
from common.forms import BaseForm, TooltipLabel
from models_provider.impl.volcanic_engine_model_provider.credential.stt_base import (
    VolcanicEngineV3STTModelCredential,
)

DEFAULT_API_URL = "https://openspeech.bytedance.com/api/v3/auc/bigmodel/submit"


class VolcanicEngineBigModelSTTModelParams(BaseForm):
    format = forms.SingleSelect(
        TooltipLabel(_("Audio format"), _("Format of the audio file submitted for recognition")),
        required=True,
        default_value="mp3",
        text_field="label",
        value_field="value",
        option_list=[
            {"label": "wav", "value": "wav"},
            {"label": "mp3", "value": "mp3"},
            {"label": "ogg", "value": "ogg"},
            {"label": "spx", "value": "spx"},
            {"label": "amr", "value": "amr"},
            {"label": "aac", "value": "aac"},
            {"label": "m4a", "value": "m4a"},
        ],
    )


class VolcanicEngineBigModelSTTModelCredential(VolcanicEngineV3STTModelCredential):
    volcanic_api_url = forms.TextInputField("API URL", required=True, default_value=DEFAULT_API_URL)
    volcanic_token = forms.PasswordInputField("API Key", required=True)

    def get_model_params_setting_form(self, model_name):
        return VolcanicEngineBigModelSTTModelParams()
