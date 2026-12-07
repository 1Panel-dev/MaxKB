import base64
import gzip
import json
from io import BytesIO
from unittest.mock import Mock, patch

from django.test import SimpleTestCase


def _response_packet(text, sequence=1, is_last=True):
    payload = gzip.compress(json.dumps({"code": 0, "result": {"text": text}}, ensure_ascii=False).encode())
    flags = 0x01 | (0x02 if is_last else 0)
    return (
        bytes([0x11, (0x09 << 4) | flags, 0x11, 0x00])
        + sequence.to_bytes(4, "big", signed=True)
        + len(payload).to_bytes(4, "big")
        + payload
    )


def _request_packet(packet):
    message_type = packet[1] >> 4
    flags = packet[1] & 0x0F
    sequence = int.from_bytes(packet[4:8], "big", signed=True)
    payload_size = int.from_bytes(packet[8:12], "big")
    payload = gzip.decompress(packet[12 : 12 + payload_size])
    return message_type, flags, sequence, payload


class _FakeWebSocket:
    def __init__(self, responses):
        self.responses = list(responses)
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        return False

    async def send(self, packet):
        self.sent.append(packet)

    async def recv(self):
        if not self.responses:
            raise AssertionError("client read more WebSocket responses than expected")
        return self.responses.pop(0)


class VolcanicSttTests(SimpleTestCase):
    def test_provider_registers_legacy_asr_and_v3_stt_protocols(self):
        from models_provider.impl.volcanic_engine_model_provider.volcanic_engine_model_provider import (
            VolcanicEngineModelProvider,
        )

        manager = VolcanicEngineModelProvider().get_model_info_manage()
        stt_names = {model.name for model in manager.model_list if model.model_type == "STT"}

        self.assertEqual(stt_names, {"asr", "bigmodel", "bigmodel-nostream", "seed-asr-realtime-2.0"})
        self.assertEqual(manager.default_model_dict["STT"].name, "bigmodel-nostream")

    def test_legacy_asr_keeps_v2_credential_and_model(self):
        from models_provider.impl.volcanic_engine_model_provider.volcanic_engine_model_provider import (
            VolcanicEngineModelProvider,
        )

        manager = VolcanicEngineModelProvider().get_model_info_manage()
        legacy = manager.get_model_info("STT", "asr")
        fields = {item["field"]: item for item in legacy.model_credential.to_form_list()}

        self.assertEqual(legacy.model_class.__name__, "VolcanicEngineSpeechToText")
        self.assertEqual(legacy.model_credential.__class__.__name__, "VolcanicEngineSTTModelCredential")
        self.assertEqual(
            fields["volcanic_api_url"]["default_value"],
            "wss://openspeech.bytedance.com/api/v2/asr",
        )
        self.assertTrue(fields["volcanic_app_id"]["required"])
        self.assertTrue(fields["volcanic_token"]["required"])
        self.assertTrue(fields["volcanic_cluster"]["required"])

    def test_recording_file_credential_uses_api_key_and_submit_url(self):
        from models_provider.impl.volcanic_engine_model_provider.credential.bigModel_stt import (
            VolcanicEngineBigModelSTTModelCredential,
        )

        credential = VolcanicEngineBigModelSTTModelCredential()
        fields = {item["field"]: item for item in credential.to_form_list()}

        self.assertEqual(
            fields["volcanic_api_url"]["default_value"],
            "https://openspeech.bytedance.com/api/v3/auc/bigmodel/submit",
        )
        self.assertEqual(fields["volcanic_token"]["label"], "API Key")
        self.assertNotIn("volcanic_app_id", fields)
        param_fields = {
            item["field"]: item for item in credential.get_model_params_setting_form("bigmodel").to_form_list()
        }
        self.assertEqual(
            {item["value"] for item in param_fields["format"]["option_list"]},
            {"wav", "mp3", "ogg", "spx", "amr", "aac", "m4a"},
        )

    def test_one_sentence_credential_uses_v3_websocket_defaults(self):
        from models_provider.impl.volcanic_engine_model_provider.credential.one_sentence_stt import (
            VolcanicEngineOneSentenceSTTModelCredential,
        )

        credential = VolcanicEngineOneSentenceSTTModelCredential()
        credential_fields = {item["field"]: item for item in credential.to_form_list()}
        param_fields = {
            item["field"]: item for item in credential.get_model_params_setting_form("bigmodel-nostream").to_form_list()
        }

        self.assertEqual(
            credential_fields["volcanic_api_url"]["default_value"],
            "wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream",
        )
        self.assertNotIn("volcanic_app_id", credential_fields)
        self.assertEqual(param_fields["resource_id"]["default_value"], "volc.seedasr.sauc.duration")
        self.assertEqual(param_fields["format"]["default_value"], "mp3")

    def test_realtime_credential_uses_v3_websocket_defaults(self):
        from models_provider.impl.volcanic_engine_model_provider.credential.realtime_stt import (
            VolcanicEngineRealtimeSTTModelCredential,
        )

        credential = VolcanicEngineRealtimeSTTModelCredential()
        credential_fields = {item["field"]: item for item in credential.to_form_list()}
        param_fields = {
            item["field"]: item
            for item in credential.get_model_params_setting_form("seed-asr-realtime-2.0").to_form_list()
        }

        self.assertEqual(
            credential_fields["volcanic_api_url"]["default_value"],
            "wss://openspeech.bytedance.com/api/v3/speech-to-text/realtime",
        )
        self.assertNotIn("volcanic_app_id", credential_fields)
        self.assertEqual(param_fields["model"]["default_value"], "seed-asr-realtime-2.0")

    def test_recording_file_model_uses_submit_and_query(self):
        from models_provider.impl.volcanic_engine_model_provider.model.bigModel_stt import (
            VolcanicEngineBigModelSpeechToText,
        )

        submit_response = Mock(
            status_code=200,
            headers={
                "X-Api-Status-Code": "20000000",
                "X-Api-Message": "OK",
                "X-Api-Request-Id": "task-id",
                "X-Tt-Logid": "log-id",
            },
        )
        completed_response = Mock(
            status_code=200,
            headers={
                "X-Api-Status-Code": "20000000",
                "X-Api-Message": "OK",
            },
        )
        completed_response.json.return_value = {"result": {"text": "录音转写结果"}}
        model = VolcanicEngineBigModelSpeechToText(
            volcanic_token="api-key",
            volcanic_api_url="https://openspeech.bytedance.com/api/v3/auc/bigmodel/submit",
            params={"format": "mp3", "language": "zh-CN", "enable_itn": False},
        )

        with patch("requests.post", side_effect=[submit_response, completed_response]) as post:
            text = model.speech_to_text("https://cdn.example.com/audio.mp3")

        self.assertEqual(text, "录音转写结果")
        self.assertEqual(post.call_count, 2)
        submit = post.call_args_list[0]
        self.assertEqual(submit.args[0], "https://openspeech.bytedance.com/api/v3/auc/bigmodel/submit")
        self.assertEqual(
            submit.kwargs["json"],
            {
                "audio": {"url": "https://cdn.example.com/audio.mp3", "format": "mp3", "language": "zh-CN"},
                "request": {"model_name": "bigmodel", "enable_itn": False},
            },
        )
        self.assertEqual(submit.kwargs["headers"]["X-Api-Key"], "api-key")
        self.assertEqual(submit.kwargs["headers"]["X-Api-Resource-Id"], "volc.seedasr.auc")
        self.assertEqual(submit.kwargs["headers"]["X-Api-Sequence"], "-1")
        self.assertFalse(submit.kwargs["allow_redirects"])

        query = post.call_args_list[1]
        self.assertEqual(query.args[0], "https://openspeech.bytedance.com/api/v3/auc/bigmodel/query")
        self.assertEqual(query.kwargs["json"], {})
        self.assertEqual(query.kwargs["headers"]["X-Api-Request-Id"], "task-id")
        self.assertNotIn("X-Api-Sequence", query.kwargs["headers"])

    def test_recording_file_model_rejects_local_file(self):
        from models_provider.impl.volcanic_engine_model_provider.model.bigModel_stt import (
            VolcanicEngineBigModelSpeechToText,
        )

        model = VolcanicEngineBigModelSpeechToText(
            volcanic_token="api-key",
            volcanic_api_url="https://openspeech.bytedance.com/api/v3/auc/bigmodel/submit",
            params={"format": "mp3"},
        )

        with (
            patch("requests.post", side_effect=AssertionError("local audio cannot use the recording-file API")),
            patch("websockets.connect", side_effect=AssertionError("recording-file model must not use WebSocket")),
            self.assertRaisesRegex(ValueError, "public HTTP"),
        ):
            model.speech_to_text(BytesIO(b"audio"))

    def test_recording_file_check_auth_uses_public_audio_sample(self):
        from models_provider.impl.volcanic_engine_model_provider.model.bigModel_stt import (
            VolcanicEngineBigModelSpeechToText,
        )

        model = VolcanicEngineBigModelSpeechToText(
            volcanic_token="api-key",
            volcanic_api_url="https://openspeech.bytedance.com/api/v3/auc/bigmodel/submit",
            params={"format": "mp3"},
        )

        with patch.object(VolcanicEngineBigModelSpeechToText, "speech_to_text") as speech_to_text:
            model.check_auth()

        speech_to_text.assert_called_once_with(
            "https://lf3-static.bytednsdoc.com/obj/eden-cn/lm_hz_ihsph/ljhwZthlaukjlkulzlp/"
            "console/bigtts/zh_female_cancan_mars_bigtts.mp3"
        )

    def test_one_sentence_model_uses_binary_websocket_protocol(self):
        from models_provider.impl.volcanic_engine_model_provider.model.one_sentence_stt import (
            VolcanicEngineOneSentenceSpeechToText,
        )

        websocket = _FakeWebSocket([_response_packet("你好")])
        model = VolcanicEngineOneSentenceSpeechToText(
            volcanic_token="api-key",
            volcanic_api_url="wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream",
            params={
                "format": "mp3",
                "rate": 16000,
                "bits": 16,
                "channel": 1,
                "language": "zh-CN",
                "resource_id": "volc.seedasr.sauc.concurrent",
                "chunk_size": 4,
                "enable_itn": True,
                "enable_punc": False,
                "enable_ddc": True,
            },
        )

        with patch("websockets.connect", return_value=websocket) as connect:
            text = model.speech_to_text(BytesIO(b"abcdef"))

        self.assertEqual(text, "你好")
        self.assertEqual(connect.call_args.args[0], "wss://openspeech.bytedance.com/api/v3/sauc/bigmodel_nostream")
        headers = connect.call_args.kwargs["additional_headers"]
        self.assertEqual(headers["X-Api-Key"], "api-key")
        self.assertEqual(headers["X-Api-Resource-Id"], "volc.seedasr.sauc.concurrent")
        self.assertIn("X-Api-Request-Id", headers)

        full_request = _request_packet(websocket.sent[0])
        self.assertEqual(full_request[:3], (0x01, 0x01, 1))
        request_payload = json.loads(full_request[3])
        self.assertEqual(
            request_payload,
            {
                "audio": {
                    "format": "mp3",
                    "rate": 16000,
                    "bits": 16,
                    "channel": 1,
                    "language": "zh-CN",
                },
                "request": {
                    "model_name": "bigmodel",
                    "enable_itn": True,
                    "enable_punc": False,
                    "enable_ddc": True,
                },
            },
        )

        audio_packets = [_request_packet(packet) for packet in websocket.sent[1:]]
        self.assertEqual(b"".join(packet[3] for packet in audio_packets), b"abcdef")
        self.assertEqual(audio_packets[-1][:2], (0x02, 0x03))
        self.assertLess(audio_packets[-1][2], 0)

    def test_realtime_model_uses_json_event_protocol(self):
        from models_provider.impl.volcanic_engine_model_provider.model.realtime_stt import (
            VolcanicEngineRealtimeSpeechToText,
        )

        websocket = _FakeWebSocket(
            [
                json.dumps({"type": "session.created", "event_id": "event-1", "session": {"id": "session-id"}}),
                json.dumps(
                    {
                        "type": "conversation.item.input_audio_transcription.completed",
                        "event_id": "event-2",
                        "item_id": "item-1",
                        "content_index": 0,
                        "transcript": "你好",
                    },
                    ensure_ascii=False,
                ),
                json.dumps(
                    {
                        "type": "conversation.item.input_audio_transcription.completed",
                        "event_id": "event-3",
                        "item_id": "item-2",
                        "content_index": 0,
                        "transcript": "世界",
                    },
                    ensure_ascii=False,
                ),
                json.dumps({"type": "session.closed", "event_id": "event-4"}),
            ]
        )
        model = VolcanicEngineRealtimeSpeechToText(
            volcanic_token="api-key",
            volcanic_api_url="wss://openspeech.bytedance.com/api/v3/speech-to-text/realtime",
            params={
                "model": "seed-asr-realtime-2.0",
                "format": "mp3",
                "rate": 16000,
                "chunk_size": 4,
                "enable_itn": True,
                "enable_punc": False,
                "enable_ddc": False,
                "turn_detection": {"type": "server_vad", "silence_duration_ms": 500},
            },
        )

        with patch("websockets.connect", return_value=websocket) as connect:
            text = model.speech_to_text(BytesIO(b"abcdef"))

        self.assertEqual(text, "你好世界")
        self.assertEqual(connect.call_args.args[0], "wss://openspeech.bytedance.com/api/v3/speech-to-text/realtime")
        self.assertEqual(connect.call_args.kwargs["additional_headers"], {"X-Api-Key": "api-key"})

        session_create = json.loads(websocket.sent[0])
        self.assertEqual(session_create["type"], "session.create")
        self.assertEqual(session_create["session"]["type"], "transcription")
        session_input = session_create["session"]["audio"]["input"]
        self.assertEqual(
            session_input["format"],
            {"type": "mp3", "rate": 16000},
        )
        self.assertEqual(session_input["transcription"]["model"], "seed-asr-realtime-2.0")
        self.assertEqual(
            session_input["extension"]["request"],
            {"enable_itn": True, "enable_punc": False, "enable_ddc": False},
        )
        self.assertEqual(
            session_input["turn_detection"],
            {"type": "server_vad", "silence_duration_ms": 500},
        )

        append_events = [json.loads(packet) for packet in websocket.sent[1:-1]]
        self.assertEqual([event["type"] for event in append_events], ["input_audio_buffer.append"] * 2)
        self.assertEqual(
            b"".join(base64.b64decode(event["audio"]) for event in append_events),
            b"abcdef",
        )
        self.assertEqual(json.loads(websocket.sent[-1])["type"], "session.close")
