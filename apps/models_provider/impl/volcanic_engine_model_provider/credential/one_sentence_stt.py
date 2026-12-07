# coding=utf-8
from django.utils.translation import gettext as _

from common import forms
from common.forms import BaseForm, TooltipLabel
from common.forms.switch_field import SwitchField
from models_provider.impl.volcanic_engine_model_provider.credential.stt_base import (
    VolcanicEngineV3STTModelCredential,
)

DEFAULT_API_URL = "wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream"


class VolcanicEngineOneSentenceSTTModelParams(BaseForm):
    resource_id = forms.SingleSelect(
        TooltipLabel(_("Resource ID"), _("Use concurrent for higher concurrency and separate billing")),
        required=True,
        default_value="volc.seedasr.sauc.duration",
        text_field="label",
        value_field="value",
        option_list=[
            {"label": "duration", "value": "volc.seedasr.sauc.duration"},
            {"label": "concurrent", "value": "volc.seedasr.sauc.concurrent"},
        ],
    )
    format = forms.SingleSelect(
        _("Audio format"),
        required=True,
        default_value="mp3",
        text_field="label",
        value_field="value",
        option_list=[
            {"label": "wav", "value": "wav"},
            {"label": "mp3", "value": "mp3"},
            {"label": "ogg", "value": "ogg"},
        ],
    )
    rate = forms.SliderField(
        _("Sample rate"),
        required=True,
        default_value=16000,
        _min=8000,
        _max=48000,
        _step=8000,
        precision=0,
    )
    bits = forms.SliderField(
        _("Sample bits"),
        required=True,
        default_value=16,
        _min=8,
        _max=32,
        _step=8,
        precision=0,
    )
    channel = forms.SliderField(
        _("Channels"),
        required=True,
        default_value=1,
        _min=1,
        _max=2,
        _step=1,
        precision=0,
    )
    language = forms.TextInputField(_("Language"), required=False, default_value="zh-CN")
    chunk_size = forms.SliderField(
        TooltipLabel(_("Chunk size"), _("Audio bytes sent in each WebSocket frame")),
        required=True,
        default_value=6400,
        _min=1600,
        _max=32000,
        _step=1600,
        precision=0,
    )
    enable_itn = SwitchField(_("Inverse text normalization"), default_value=True)
    enable_punc = SwitchField(_("Punctuation"), default_value=True)
    enable_ddc = SwitchField(_("Semantic smoothing"), default_value=False)


class VolcanicEngineOneSentenceSTTModelCredential(VolcanicEngineV3STTModelCredential):
    volcanic_token = forms.PasswordInputField("API Key", required=True)
    volcanic_api_url = forms.TextInputField("API URL", required=True, default_value=DEFAULT_API_URL)

    def get_model_params_setting_form(self, model_name):
        return VolcanicEngineOneSentenceSTTModelParams()
