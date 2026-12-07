# coding=utf-8
from django.utils.translation import gettext as _

from common import forms
from common.forms import BaseForm, TooltipLabel
from common.forms.switch_field import SwitchField
from models_provider.impl.volcanic_engine_model_provider.credential.stt_base import (
    VolcanicEngineV3STTModelCredential,
)

DEFAULT_API_URL = "wss://openspeech.bytedance.com/api/v3/speech-to-text/realtime"
DEFAULT_MODEL = "seed-asr-realtime-2.0"


class VolcanicEngineRealtimeSTTModelParams(BaseForm):
    model = forms.TextInputField(_("Model"), required=True, default_value=DEFAULT_MODEL)
    format = forms.SingleSelect(
        _("Audio format"),
        required=True,
        default_value="mp3",
        text_field="label",
        value_field="value",
        option_list=[
            {"label": "pcm", "value": "pcm"},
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
    delay = forms.SingleSelect(
        _("Latency mode"),
        required=True,
        default_value="high",
        text_field="label",
        value_field="value",
        option_list=[
            {"label": "low", "value": "low"},
            {"label": "medium", "value": "medium"},
            {"label": "high", "value": "high"},
        ],
    )
    silence_duration_ms = forms.SliderField(
        TooltipLabel(_("VAD silence duration"), _("Milliseconds of silence before ending a sentence")),
        required=True,
        default_value=800,
        _min=100,
        _max=5000,
        _step=100,
        precision=0,
    )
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
    enable_speaker_info = SwitchField(_("Speaker separation"), default_value=False)


class VolcanicEngineRealtimeSTTModelCredential(VolcanicEngineV3STTModelCredential):
    volcanic_api_url = forms.TextInputField("API URL", required=True, default_value=DEFAULT_API_URL)
    volcanic_token = forms.PasswordInputField("API Key", required=True)

    def get_model_params_setting_form(self, model_name):
        return VolcanicEngineRealtimeSTTModelParams()
