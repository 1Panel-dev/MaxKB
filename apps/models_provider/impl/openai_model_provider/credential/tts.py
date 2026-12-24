# coding=utf-8
from typing import Dict

from django.utils.translation import gettext_lazy as _, gettext

from common import forms
from common.exception.app_exception import AppApiException
from common.forms import BaseForm, TooltipLabel
from models_provider.base_model_provider import BaseModelCredential, ValidCode
from common.utils.logger import maxkb_logger
from models_provider.impl.openai_model_provider.model.tts import (
    MIMO_V25_TTS_VOICECLONE_MODEL,
    MIMO_V25_TTS_VOICEDESIGN_MODEL,
    MIMO_V25_TTS_VOICES,
    is_mimo_v25_tts_model,
)


class OpenAITTSModelGeneralParams(BaseForm):
    # alloy, echo, fable, onyx, nova, shimmer
    voice = forms.SingleSelect(
        TooltipLabel(
            "Voice",
            _(
                "Try out the different sounds (Alloy, Echo, Fable, Onyx, Nova, and Sparkle) to find one that suits your desired tone and audience. The current voiceover is optimized for English."
            ),
        ),
        required=True,
        default_value="alloy",
        text_field="value",
        value_field="value",
        option_list=[
            {"text": "alloy", "value": "alloy"},
            {"text": "echo", "value": "echo"},
            {"text": "fable", "value": "fable"},
            {"text": "onyx", "value": "onyx"},
            {"text": "nova", "value": "nova"},
            {"text": "shimmer", "value": "shimmer"},
        ],
    )


class MiMoV25TTSPresetModelGeneralParams(BaseForm):
    voice = forms.SingleSelect(
        TooltipLabel("Voice", _("Select a preset voice supported by MiMo TTS 2.5.")),
        required=True,
        default_value="mimo_default",
        text_field="value",
        value_field="value",
        option_list=[{"text": voice, "value": voice} for voice in MIMO_V25_TTS_VOICES],
    )


class MiMoV25TTSVoiceDesignModelGeneralParams(BaseForm):
    voice_prompt = forms.BaseField(
        input_type="TextareaInput",
        label=TooltipLabel("Voice Description", _("Describe the voice you want MiMo TTS 2.5 to generate.")),
        required=True,
    )


class MiMoV25TTSVoiceCloneModelGeneralParams(BaseForm):
    voice = forms.BaseField(
        input_type="TextareaInput",
        label=TooltipLabel(
            "Voice Sample",
            _(
                "Enter a Base64 audio sample with its data URI prefix, such as "
                "data:audio/mpeg;base64,... or data:audio/wav;base64,... (max 10 MB)."
            ),
        ),
        required=True,
    )


class OpenAITTSModelCredential(BaseForm, BaseModelCredential):
    api_base = forms.TextInputField("API URL", required=True, default_value="https://api.openai.com/v1")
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
        if not any(list(filter(lambda mt: mt.get("value") == model_type, model_type_list))):
            raise AppApiException(
                ValidCode.valid_error.value,
                gettext("{model_type} Model type is not supported").format(model_type=model_type),
            )

        for key in ["api_base", "api_key"]:
            if key not in model_credential:
                if raise_exception:
                    raise AppApiException(ValidCode.valid_error.value, gettext("{key}  is required").format(key=key))
                else:
                    return False
        try:
            model = provider.get_model(model_type, model_name, model_credential, **model_params)
            model.check_auth()
        except Exception as e:
            maxkb_logger.error(f"Exception: {e}", exc_info=True)
            if isinstance(e, AppApiException):
                raise e
            if raise_exception:
                raise AppApiException(
                    ValidCode.valid_error.value,
                    str(e),
                )
            else:
                return False
        return True

    def encryption_dict(self, model: Dict[str, object]):
        return {**model, "api_key": super().encryption(model.get("api_key", ""))}

    def get_model_params_setting_form(self, model_name):
        normalized_model_name = str(model_name or "").lower()
        if normalized_model_name == MIMO_V25_TTS_VOICEDESIGN_MODEL:
            return MiMoV25TTSVoiceDesignModelGeneralParams()
        if normalized_model_name == MIMO_V25_TTS_VOICECLONE_MODEL:
            return MiMoV25TTSVoiceCloneModelGeneralParams()
        if is_mimo_v25_tts_model(normalized_model_name):
            return MiMoV25TTSPresetModelGeneralParams()
        return OpenAITTSModelGeneralParams()
