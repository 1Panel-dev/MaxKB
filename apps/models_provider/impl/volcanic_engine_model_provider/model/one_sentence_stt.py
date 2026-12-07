# coding=utf-8
import asyncio
import gzip
import json
import os
import uuid
from typing import Dict

import websockets

from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.base_stt import BaseSpeechToText
from models_provider.impl.volcanic_engine_model_provider.model.stt_protocol import (
    CLIENT_AUDIO_ONLY_REQUEST,
    CLIENT_FULL_REQUEST,
    NEG_SEQUENCE_1,
    POS_SEQUENCE,
    generate_header,
    parse_response,
)

DEFAULT_API_URL = "wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream"
DEFAULT_RESOURCE_ID = "volc.seedasr.sauc.duration"
CONNECT_TIMEOUT = 10
RECEIVE_TIMEOUT = 60


class VolcanicEngineOneSentenceSpeechToText(MaxKBBaseModel, BaseSpeechToText):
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
        return VolcanicEngineOneSentenceSpeechToText(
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
        request_payload = self._build_request_payload()
        chunk_size = int(self.params.get("chunk_size", 6400))
        chunks = [audio[index : index + chunk_size] for index in range(0, len(audio), chunk_size)] or [b""]

        headers = {
            "X-Api-Key": self.volcanic_token,
            "X-Api-Resource-Id": self.params.get("resource_id", DEFAULT_RESOURCE_ID),
            "X-Api-Request-Id": str(uuid.uuid4()),
        }
        async with websockets.connect(
            self.volcanic_api_url,
            additional_headers=headers,
            max_size=1000000000,
            open_timeout=CONNECT_TIMEOUT,
            close_timeout=CONNECT_TIMEOUT,
        ) as websocket:
            await websocket.send(
                self._packet(
                    CLIENT_FULL_REQUEST,
                    POS_SEQUENCE,
                    1,
                    json.dumps(request_payload, ensure_ascii=False).encode("utf-8"),
                )
            )
            for sequence, chunk in enumerate(chunks, start=2):
                is_last = sequence == len(chunks) + 1
                await websocket.send(
                    self._packet(
                        CLIENT_AUDIO_ONLY_REQUEST,
                        NEG_SEQUENCE_1 if is_last else POS_SEQUENCE,
                        -sequence if is_last else sequence,
                        chunk,
                    )
                )

            text = ""
            for _ in range(10000):
                result = parse_response(await asyncio.wait_for(websocket.recv(), timeout=RECEIVE_TIMEOUT))
                payload = result.get("payload_msg") or {}
                if payload.get("code", 0) != 0:
                    raise RuntimeError(
                        f"Volcano one-sentence ASR failed: code={payload.get('code')}, message={payload.get('message')}"
                    )
                text = self._extract_text(payload) or text
                if result.get("is_last_package"):
                    return text
        raise RuntimeError("Volcano one-sentence ASR response did not finish")

    def _build_request_payload(self):
        audio = {
            "format": self.params.get("format", "mp3"),
            "rate": int(self.params.get("rate", 16000)),
            "bits": int(self.params.get("bits", 16)),
            "channel": int(self.params.get("channel", 1)),
        }
        if self.params.get("language"):
            audio["language"] = self.params["language"]

        request = {
            "model_name": "bigmodel",
            "enable_itn": self.params.get("enable_itn", True),
            "enable_punc": self.params.get("enable_punc", True),
            "enable_ddc": self.params.get("enable_ddc", False),
        }
        return {"audio": audio, "request": request}

    @staticmethod
    def _packet(message_type, flags, sequence, payload):
        compressed_payload = gzip.compress(payload)
        packet = bytearray(generate_header(message_type=message_type, message_type_specific_flags=flags))
        packet.extend(sequence.to_bytes(4, "big", signed=True))
        packet.extend(len(compressed_payload).to_bytes(4, "big"))
        packet.extend(compressed_payload)
        return packet

    @staticmethod
    def _extract_text(payload):
        result = payload.get("result") or {}
        if isinstance(result, list):
            return "".join(item.get("text", "") for item in result if isinstance(item, dict))
        if isinstance(result, dict):
            return result.get("text", "")
        return ""
