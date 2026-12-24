import base64
from typing import Dict

from openai import OpenAI

from common.config.tokenizer_manage_config import TokenizerManage
from common.utils.common import _remove_empty_lines
from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.base_tts import BaseTextToSpeech


MIMO_V25_TTS_MODEL = "mimo-v2.5-tts"
MIMO_V25_TTS_VOICEDESIGN_MODEL = "mimo-v2.5-tts-voicedesign"
MIMO_V25_TTS_VOICECLONE_MODEL = "mimo-v2.5-tts-voiceclone"
MIMO_V25_TTS_VOICES = (
    "mimo_default",
    "冰糖",
    "茉莉",
    "苏打",
    "白桦",
    "Mia",
    "Chloe",
    "Milo",
    "Dean",
)
OPENAI_TTS_VOICES = {"alloy", "echo", "fable", "onyx", "nova", "shimmer"}


def is_mimo_v25_tts_model(model_name):
    return str(model_name or "").lower().startswith(MIMO_V25_TTS_MODEL)


def custom_get_token_ids(text: str):
    tokenizer = TokenizerManage.get_tokenizer()
    return tokenizer.encode(text)


class OpenAITextToSpeech(MaxKBBaseModel, BaseTextToSpeech):
    api_base: str
    api_key: str
    model: str
    params: dict

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.api_key = kwargs.get("api_key")
        self.api_base = kwargs.get("api_base")
        self.model = kwargs.get("model")
        self.params = kwargs.get("params")

    @staticmethod
    def is_cache_model():
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        normalized_model_name = str(model_name or "").lower()
        if normalized_model_name in {MIMO_V25_TTS_VOICEDESIGN_MODEL, MIMO_V25_TTS_VOICECLONE_MODEL}:
            default_params = {}
        elif is_mimo_v25_tts_model(normalized_model_name):
            default_params = {"voice": "mimo_default"}
        else:
            default_params = {"voice": "alloy"}
        optional_params = {"params": default_params}
        for key, value in model_kwargs.items():
            if key not in ["model_id", "use_local", "streaming"]:
                optional_params["params"][key] = value
        return OpenAITextToSpeech(
            model=model_name,
            api_base=model_credential.get("api_base"),
            api_key=model_credential.get("api_key"),
            **optional_params,
        )

    def check_auth(self):
        client = OpenAI(base_url=self.api_base, api_key=self.api_key)
        response_list = client.models.with_raw_response.list()
        # print(response_list)

    def text_to_speech(self, text):
        client = OpenAI(base_url=self.api_base, api_key=self.api_key)
        text = _remove_empty_lines(text)
        if is_mimo_v25_tts_model(self.model):
            normalized_model_name = str(self.model or "").lower()
            audio_params = dict(self.params or {})
            voice_prompt = audio_params.pop("voice_prompt", None)
            messages = []
            if normalized_model_name == MIMO_V25_TTS_VOICEDESIGN_MODEL:
                if not voice_prompt:
                    raise ValueError("Voice prompt is required for mimo-v2.5-tts-voicedesign")
                audio_params.pop("voice", None)
                messages.append({"role": "user", "content": voice_prompt})
            elif normalized_model_name == MIMO_V25_TTS_VOICECLONE_MODEL:
                if not audio_params.get("voice"):
                    raise ValueError("Voice sample is required for mimo-v2.5-tts-voiceclone")
            elif audio_params.get("voice") in OPENAI_TTS_VOICES or not audio_params.get("voice"):
                audio_params["voice"] = "mimo_default"
            messages.append({"role": "assistant", "content": text})
            audio_params["format"] = "mp3"
            completion = client.chat.completions.create(
                model=self.model,
                messages=messages,
                audio=audio_params,
            )
            return base64.b64decode(completion.choices[0].message.audio.data)
        with client.audio.speech.with_streaming_response.create(
            model=self.model, input=text, **self.params
        ) as response:
            return response.read()
