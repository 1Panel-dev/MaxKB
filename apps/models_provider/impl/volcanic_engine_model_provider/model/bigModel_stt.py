# coding=utf-8
import time
import uuid
from typing import Dict
from urllib.parse import urlparse, urlunparse

import requests

from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.base_stt import BaseSpeechToText

DEFAULT_ASYNC_SUBMIT_URL = "https://openspeech.bytedance.com/api/v3/auc/bigmodel/submit"
DEFAULT_ASYNC_RESOURCE_ID = "volc.seedasr.auc"
DEFAULT_AUTH_AUDIO_URL = (
    "https://lf3-static.bytednsdoc.com/obj/eden-cn/lm_hz_ihsph/ljhwZthlaukjlkulzlp/"
    "console/bigtts/zh_female_cancan_mars_bigtts.mp3"
)
REQUEST_TIMEOUT = (10, 60)
POLL_TIMEOUT = 3 * 60 * 60
SUCCESS_CODE = "20000000"
PENDING_CODES = {"20000001", "20000002"}
AUDIO_PARAM_KEYS = ("language", "codec", "rate", "bits", "channel")
REQUEST_PARAM_KEYS = (
    "enable_itn",
    "enable_punc",
    "enable_ddc",
    "enable_channel_split",
    "enable_speaker_info",
    "ssd_version",
    "show_utterances",
    "show_speech_rate",
    "show_volume",
    "enable_auto_lang",
    "enable_emotion_detection",
    "enable_gender_detection",
    "enable_age_detection",
    "vad_segment",
    "end_window_size",
    "sensitive_words_filter",
    "enable_poi_fc",
    "enable_music_fc",
    "corpus",
    "callback",
    "callback_data",
)


class VolcanicEngineBigModelSpeechToText(MaxKBBaseModel, BaseSpeechToText):
    volcanic_api_url: str
    volcanic_token: str
    params: dict

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.volcanic_api_url = kwargs.get("volcanic_api_url") or DEFAULT_ASYNC_SUBMIT_URL
        self.volcanic_token = kwargs.get("volcanic_token")
        self.params = kwargs.get("params") or {}

    @staticmethod
    def is_cache_model():
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        return VolcanicEngineBigModelSpeechToText(
            volcanic_api_url=model_credential.get("volcanic_api_url"),
            volcanic_token=model_credential.get("volcanic_token"),
            params=model_kwargs,
        )

    def check_auth(self):
        self.speech_to_text(DEFAULT_AUTH_AUDIO_URL)

    def speech_to_text(self, audio_file):
        if not isinstance(audio_file, str):
            raise ValueError("The Volcano recording-file API requires a public HTTP audio URL")
        parsed = urlparse(audio_file)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("The Volcano recording-file API requires a public HTTP audio URL")

        request_id = str(uuid.uuid4())
        submit_response = requests.post(
            self.volcanic_api_url,
            json=self._build_submit_body(audio_file),
            headers=self._build_headers(request_id, include_sequence=True),
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
        )
        self._raise_for_status(submit_response, "submit")

        task_id = submit_response.headers.get("X-Api-Request-Id") or request_id
        return self._poll_result(task_id)

    def _build_submit_body(self, audio_url):
        audio = {"url": audio_url, "format": self.params.get("format", "mp3")}
        for key in AUDIO_PARAM_KEYS:
            if key in self.params:
                audio[key] = self.params[key]

        request = {"model_name": "bigmodel"}
        for key in REQUEST_PARAM_KEYS:
            if key in self.params:
                request[key] = self.params[key]
        return {"audio": audio, "request": request}

    def _build_headers(self, task_id, include_sequence=False):
        headers = {
            "X-Api-Key": self.volcanic_token,
            "X-Api-Resource-Id": DEFAULT_ASYNC_RESOURCE_ID,
            "X-Api-Request-Id": task_id,
        }
        if include_sequence:
            headers["X-Api-Sequence"] = "-1"
        return headers

    def _poll_result(self, task_id):
        query_url = self._get_query_url()
        deadline = time.monotonic() + POLL_TIMEOUT
        while True:
            response = requests.post(
                query_url,
                json={},
                headers=self._build_headers(task_id),
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
            )
            code = response.headers.get("X-Api-Status-Code", "")
            if code == SUCCESS_CODE:
                self._raise_for_status(response, "query")
                return self._extract_text(response.json())
            if code not in PENDING_CODES:
                self._raise_for_status(response, "query")
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Volcano recording-file task timed out: {task_id}")
            time.sleep(1)

    def _get_query_url(self):
        parsed = urlparse(self.volcanic_api_url)
        if not parsed.path.endswith("/submit"):
            raise ValueError("The Volcano recording-file API URL must end with /submit")
        return urlunparse(parsed._replace(path=f"{parsed.path[: -len('/submit')]}/query"))

    @staticmethod
    def _raise_for_status(response, operation):
        code = response.headers.get("X-Api-Status-Code", "")
        if response.status_code == 200 and code == SUCCESS_CODE:
            return
        message = response.headers.get("X-Api-Message", "")
        log_id = response.headers.get("X-Tt-Logid", "")
        raise RuntimeError(
            f"Volcano recording-file {operation} failed: status={response.status_code}, "
            f"code={code}, message={message}, log_id={log_id}"
        )

    @staticmethod
    def _extract_text(payload):
        result = payload.get("result") if isinstance(payload, dict) else None
        if isinstance(result, list):
            return "".join(item.get("text", "") for item in result if isinstance(item, dict))
        if isinstance(result, dict):
            return result.get("text", "")
        return ""
