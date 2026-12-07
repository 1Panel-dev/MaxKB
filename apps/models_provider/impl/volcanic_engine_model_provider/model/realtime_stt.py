# coding=utf-8
import asyncio
import base64
import json
import os
import uuid
from typing import Dict

import websockets

from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.base_stt import BaseSpeechToText

DEFAULT_API_URL = "wss://openspeech.bytedance.com/api/v3/speech-to-text/realtime"
DEFAULT_MODEL = "seed-asr-realtime-2.0"
CONNECT_TIMEOUT = 10
RECEIVE_TIMEOUT = 60
TRANSCRIPT_COMPLETED = "conversation.item.input_audio_transcription.completed"


class VolcanicEngineRealtimeSpeechToText(MaxKBBaseModel, BaseSpeechToText):
    volcanic_api_url: str
    volcanic_token: str
    params: dict

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.volcanic_api_url = kwargs.get("volcanic_api_url") or DEFAULT_API_URL
        self.volcanic_token = kwargs.get("volcanic_token")
        self.params = kwargs.get("params") or {}

    @staticmethod
    def is_cache_model():
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        return VolcanicEngineRealtimeSpeechToText(
            volcanic_api_url=model_credential.get("volcanic_api_url"),
            volcanic_token=model_credential.get("volcanic_token"),
            params=model_kwargs,
        )

    def check_auth(self):
        file_path = os.path.join(os.path.dirname(__file__), "iat_mp3_16k.mp3")
        with open(file_path, "rb") as audio_file:
            self.speech_to_text(audio_file)

    def speech_to_text(self, audio_file):
        return asyncio.run(self._recognize(audio_file.read()))

    async def _recognize(self, audio):
        async with websockets.connect(
            self.volcanic_api_url,
            additional_headers={"X-Api-Key": self.volcanic_token},
            max_size=1000000000,
            open_timeout=CONNECT_TIMEOUT,
            close_timeout=CONNECT_TIMEOUT,
        ) as websocket:
            await websocket.send(self._event("session.create", session=self._build_session()))
            for _ in range(100):
                event = await self._receive(websocket)
                self._raise_on_failure(event)
                if event.get("type") == "session.created":
                    break
            else:
                raise RuntimeError("Volcano real-time ASR did not create a session")

            chunk_size = int(self.params.get("chunk_size", 6400))
            for index in range(0, len(audio), chunk_size):
                await websocket.send(
                    self._event(
                        "input_audio_buffer.append",
                        audio=base64.b64encode(audio[index : index + chunk_size]).decode("ascii"),
                    )
                )
            await websocket.send(self._event("session.close"))

            transcripts = []
            for _ in range(10000):
                event = await self._receive(websocket)
                self._raise_on_failure(event)
                event_type = event.get("type")
                if event_type == TRANSCRIPT_COMPLETED:
                    transcripts.append(event.get("transcript", ""))
                if event_type == "session.closed":
                    return "".join(transcripts)
        raise RuntimeError("Volcano real-time ASR session did not close")

    def _build_session(self):
        transcription = {"model": self.params.get("model", DEFAULT_MODEL)}
        if self.params.get("language"):
            transcription["language"] = self.params["language"]
        if self.params.get("delay"):
            transcription["delay"] = self.params["delay"]

        turn_detection = self.params.get("turn_detection") or {
            "type": "server_vad",
            "silence_duration_ms": int(self.params.get("silence_duration_ms", 800)),
        }
        audio_input = {
            "format": {
                "type": self.params.get("format", "mp3"),
                "rate": int(self.params.get("rate", 16000)),
            },
            "transcription": transcription,
            "turn_detection": turn_detection,
        }
        request_options = {
            key: self.params[key]
            for key in ("enable_itn", "enable_punc", "enable_ddc", "enable_speaker_info")
            if key in self.params
        }
        if request_options:
            audio_input["extension"] = {"request": request_options}
        return {"type": "transcription", "audio": {"input": audio_input}}

    @staticmethod
    def _event(event_type, **payload):
        return json.dumps(
            {"type": event_type, "event_id": str(uuid.uuid4()), **payload},
            ensure_ascii=False,
        )

    @staticmethod
    async def _receive(websocket):
        message = await asyncio.wait_for(websocket.recv(), timeout=RECEIVE_TIMEOUT)
        if isinstance(message, bytes):
            message = message.decode("utf-8")
        return json.loads(message)

    @staticmethod
    def _raise_on_failure(event):
        if event.get("type") not in ("error", "session.failed"):
            return
        error = event.get("error") or {}
        message = error.get("message") if isinstance(error, dict) else None
        raise RuntimeError(f"Volcano real-time ASR failed: {message or event}")
