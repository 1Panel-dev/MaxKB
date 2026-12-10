import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from langchain_core.messages import HumanMessage


class InferenceNetProviderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from django.conf import settings

        if not settings.configured:
            settings.configure(USE_I18N=False)
        dependencies = {
            "common.utils.common": SimpleNamespace(
                encryption=Mock(), get_file_content=Mock(return_value="<svg/>"), _remove_empty_lines=Mock()
            ),
            "maxkb.conf": SimpleNamespace(PROJECT_DIR=str(Path(__file__).resolve().parents[3])),
        }
        services = patch.dict("sys.modules", dependencies)
        services.start()
        cls.addClassCleanup(services.stop)
        from models_provider.impl.inference_net_model_provider.inference_net_model_provider import (
            InferenceNetModelProvider,
        )

        cls.provider = InferenceNetModelProvider()

    def capture(self, name, base=None, params=None, stream=False, content="Hello"):
        captured = []

        def respond(request):
            body = json.loads(request.content)
            captured.append((str(request.url), body))
            if body.get("stream"):
                chunk = {
                    "id": "test",
                    "object": "chat.completion.chunk",
                    "created": 0,
                    "model": name,
                    "choices": [{"index": 0, "delta": {"content": "OK"}, "finish_reason": None}],
                }
                return httpx.Response(
                    200,
                    headers={"content-type": "text/event-stream"},
                    text=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n",
                )
            return httpx.Response(
                200,
                json={
                    "id": "test",
                    "object": "chat.completion",
                    "created": 0,
                    "model": name,
                    "choices": [
                        {"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}
                    ],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                },
            )

        credential = self.provider.get_model_credential("LLM", name)
        options = credential.get_model_params_setting_form(name).get_default_form_data()
        options.update(params or {})
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            model = self.provider.get_model(
                "LLM",
                name,
                {"api_key": "test-key", "api_base": base},
                http_client=client,
                max_retries=0,
                **options,
            )
            messages = [HumanMessage(content=content)]
            result = (
                "".join(chunk.content for chunk in model.stream(messages)) if stream else model.invoke(messages).content
            )
            self.assertEqual(result, "OK")
        self.assertEqual(len(captured), 1)
        return captured[0]

    def test_chat_and_streaming_use_default_inference_net_endpoint(self):
        url, body = self.capture("deepseek-v4.1-flash-1017")
        self.assertEqual(url, "https://api.inference.net/v1/chat/completions")
        self.assertEqual(body["model"], "deepseek-v4.1-flash-1017")

        stream_url, stream_body = self.capture("glm-5.3", stream=True)
        self.assertEqual(stream_url, "https://api.inference.net/v1/chat/completions")
        self.assertTrue(stream_body.get("stream"))

    def test_dynamic_model_list_uses_official_models_endpoint(self):
        calls = []

        def fake_get(url, headers=None, timeout=None):
            calls.append((url, headers))
            resp = Mock()
            resp.status_code = 200
            resp.json.return_value = {
                "object": "list",
                "data": [
                    {"id": "deepseek-v4.1-flash-1017", "object": "model"},
                    {"id": "glm-5.3", "object": "model"},
                ],
            }
            return resp

        with patch("models_provider.base_model_provider.requests.get", side_effect=fake_get):
            models = self.provider.get_model_list("LLM", api_key="secret-key")

        self.assertEqual(calls, [("https://api.inference.net/v1/models", {"Authorization": "Bearer secret-key"})])
        self.assertEqual([m["name"] for m in models], ["deepseek-v4.1-flash-1017", "glm-5.3"])

    def test_dynamic_model_list_falls_back_on_error(self):
        with patch("models_provider.base_model_provider.requests.get", return_value=Mock(status_code=401)):
            fallback = self.provider.get_model_list("LLM", api_key="bad-key")
        builtin = self.provider.get_model_list("LLM")
        self.assertEqual([m["name"] for m in fallback], [m["name"] for m in builtin])
        self.assertIn("deepseek-v4.1-flash-1017", [m["name"] for m in builtin])
        self.assertIn("moonshotai/kimi-k3.1-pro", [m["name"] for m in builtin])
