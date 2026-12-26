# coding=utf-8
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from langchain_core.messages import HumanMessage


class AinestraProviderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from django.conf import settings

        if not settings.configured:
            settings.configure(USE_I18N=False)

        project_dir = str(Path(__file__).resolve().parents[3])

        def read_file(file_path):
            return Path(file_path).read_text(encoding="utf-8")

        dependencies = {
            "common.utils.common": SimpleNamespace(
                encryption=lambda v: f"enc({len(str(v))})",
                get_file_content=read_file,
                _remove_empty_lines=lambda s: s,
            ),
            "common.config.tokenizer_manage_config": SimpleNamespace(
                TokenizerManage=SimpleNamespace(get_tokenizer=Mock())
            ),
            "common.utils.logger": SimpleNamespace(maxkb_logger=Mock()),
            "maxkb.conf": SimpleNamespace(PROJECT_DIR=project_dir),
        }
        services = patch.dict("sys.modules", dependencies)
        services.start()
        cls.addClassCleanup(services.stop)

        from models_provider.constants.model_provider_constants import ModelProvideConstants
        from models_provider.impl.ainestra_model_provider.ainestra_model_provider import AinestraModelProvider

        cls.registry = ModelProvideConstants
        cls.provider = AinestraModelProvider()

    def test_registered_lazily_with_svg_icon_and_model_types(self):
        self.assertIn("model_ainestra_provider", self.registry)
        info_list = self.registry.get_provider_info_list(model_type="LLM")
        entry = next((item for item in info_list if item["provider"] == "model_ainestra_provider"), None)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["name"], "Ainestra Cloud")
        self.assertIn("<svg", entry["icon"])

        embedding_list = self.registry.get_provider_info_list(model_type="EMBEDDING")
        self.assertFalse(any(item["provider"] == "model_ainestra_provider" for item in embedding_list))

        provide_info = self.provider.get_model_provide_info()
        self.assertEqual(provide_info.provider, "model_ainestra_provider")
        self.assertEqual(provide_info.name, "Ainestra Cloud")
        self.assertIn("<svg", provide_info.icon)

    def test_api_base_normalization_and_route_slug_stripping(self):
        from models_provider.impl.ainestra_model_provider.utils import (
            DEFAULT_AINESTRA_API_BASE,
            is_valid_http_url,
            normalize_ainestra_api_base,
            strip_route_slug,
        )

        self.assertEqual(normalize_ainestra_api_base(""), DEFAULT_AINESTRA_API_BASE)
        self.assertEqual(normalize_ainestra_api_base(None), DEFAULT_AINESTRA_API_BASE)
        self.assertEqual(normalize_ainestra_api_base("https://api.ainestracloud.com"), DEFAULT_AINESTRA_API_BASE)
        self.assertEqual(normalize_ainestra_api_base("https://api.ainestracloud.com/"), DEFAULT_AINESTRA_API_BASE)
        self.assertEqual(
            normalize_ainestra_api_base("https://api.ainestracloud.com/v1/chat/completions"),
            DEFAULT_AINESTRA_API_BASE,
        )
        self.assertEqual(
            normalize_ainestra_api_base("https://api.ainestracloud.com/v1/videos"),
            DEFAULT_AINESTRA_API_BASE,
        )
        self.assertEqual(
            normalize_ainestra_api_base("https://api.ainestracloud.com/team-alpha/v1/"),
            "https://api.ainestracloud.com/team-alpha/v1",
        )
        self.assertTrue(is_valid_http_url(DEFAULT_AINESTRA_API_BASE))
        self.assertFalse(is_valid_http_url("file:///etc/passwd"))
        self.assertEqual(strip_route_slug("audio/custom-chat-model"), "custom-chat-model")
        self.assertEqual(strip_route_slug("claude-sonnet-5-6"), "claude-sonnet-5-6")

    def test_dynamic_model_list_classifies_multimodal_and_strips_route_slug(self):
        items = [
            {"id": "claude-sonnet-5-6", "support_apis": ["/v1/chat/completions", "/v1/messages"]},
            {
                "id": "audio/custom-chat-model",
                "support_apis": ["/v1/chat/completions"],
            },
            {
                "id": "team-pro/vision-model-x",
                "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
            },
            {"id": "media/gpt-image-2.6-sunburst", "support_apis": ["/v1/images/generations"]},
            {"id": "video/kling-v3-pro", "support_apis": ["/v1/videos"]},
            {"id": "suno-v6", "support_apis": ["/v1/music/generations"]},
            {"id": "tripo-h-v3.1-text-to-3d", "support_apis": ["/v1/3d/generations"]},
            {"id": "text-embedding-3-large"},
        ]

        def fake_get(url, headers=None, timeout=None):
            resp = Mock()
            resp.status_code = 200
            resp.json.return_value = {"object": "list", "data": items}
            return resp

        with patch("models_provider.base_model_provider.requests.get", side_effect=fake_get):
            llms = [m["name"] for m in self.provider.get_model_list("LLM", api_key="dyn-key-1")]
            images = [m["name"] for m in self.provider.get_model_list("IMAGE", api_key="dyn-key-1")]
            ttis = [m["name"] for m in self.provider.get_model_list("TTI", api_key="dyn-key-1")]
            ttvs = [m["name"] for m in self.provider.get_model_list("TTV", api_key="dyn-key-1")]

        self.assertIn("claude-sonnet-5-6", llms)
        self.assertIn("audio/custom-chat-model", llms)
        self.assertNotIn("suno-v6", llms)
        self.assertNotIn("tripo-h-v3.1-text-to-3d", llms)
        self.assertNotIn("text-embedding-3-large", llms)
        self.assertIn("team-pro/vision-model-x", images)
        self.assertIn("media/gpt-image-2.6-sunburst", ttis)
        self.assertIn("video/kling-v3-pro", ttvs)

    def test_dynamic_model_list_falls_back_to_builtin_on_401(self):
        with patch("models_provider.base_model_provider.requests.get", return_value=Mock(status_code=401)):
            fallback = self.provider.get_model_list("LLM", api_key="bad-key-1")
        builtin = self.provider.get_model_list("LLM")
        self.assertEqual([m["name"] for m in fallback], [m["name"] for m in builtin])
        self.assertIn("claude-sonnet-5-6", [m["name"] for m in builtin])
        self.assertIn("deepseek-v4-pro", [m["name"] for m in builtin])

    def test_chat_model_requests_normalized_endpoint_and_filters_reserved_params(self):
        captured = []

        def respond(request):
            captured.append((str(request.url), json.loads(request.content), dict(request.headers)))
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "claude-sonnet-5-6",
                    "choices": [
                        {"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}
                    ],
                    "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
                },
            )

        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            model = self.provider.get_model(
                "LLM",
                "claude-sonnet-5-6",
                {"api_key": " test-key ", "api_base": "https://api.ainestracloud.com/"},
                http_client=client,
                max_retries=0,
                temperature=0.4,
                max_tokens=128,
                api_key="must-be-ignored",
                openai_api_base="https://evil.invalid/v1",
            )
            result = model.invoke([HumanMessage(content="Hi")])

        self.assertEqual(result.content, "OK")
        self.assertEqual(len(captured), 1)
        url, body, headers = captured[0]
        self.assertEqual(url, "https://api.ainestracloud.com/v1/chat/completions")
        self.assertEqual(body["model"], "claude-sonnet-5-6")
        self.assertEqual(body["temperature"], 0.4)
        self.assertEqual(headers.get("authorization"), "Bearer test-key")

    def test_tti_model_supports_url_and_b64_json_and_auth_check(self):
        tti = self.provider.get_model(
            "TTI",
            "gpt-image-2.6-sunburst",
            {"api_key": "test-key", "api_base": "https://api.ainestracloud.com"},
            size="1536x1024",
            quality="high",
            n=1,
            api_base="https://evil.invalid",
        )
        self.assertEqual(tti.api_base, "https://api.ainestracloud.com/v1")
        self.assertEqual(tti.params, {"size": "1536x1024", "quality": "high", "n": 1})

        fake_client = Mock()
        fake_client.images.generate.return_value = SimpleNamespace(
            data=[
                SimpleNamespace(url="https://cdn.example.invalid/a.png", b64_json=None),
                SimpleNamespace(url=None, b64_json="iVBORw0KGgo="),
            ]
        )
        with patch("models_provider.impl.ainestra_model_provider.model.tti.OpenAI", return_value=fake_client):
            urls = tti.generate_image("neon cityscape")
            self.assertTrue(tti.check_auth())

        self.assertEqual(urls, ["https://cdn.example.invalid/a.png", "data:image/png;base64,iVBORw0KGgo="])

    def test_ttv_model_submits_with_idempotency_key_and_polls_until_completed(self):
        ttv = self.provider.get_model(
            "TTV",
            "seedance-2.0-mini-720p",
            {"api_key": "test-key", "api_base": "https://api.ainestracloud.com/v1/"},
            duration=5,
            aspect_ratio="16:9",
            resolution="720p",
        )
        ttv.retry_delay = 0
        calls = []

        def fake_request(method, url, headers=None, json=None, timeout=None):
            calls.append((method, url, headers, json))
            resp = Mock()
            resp.raise_for_status = Mock()
            if method == "POST":
                resp.json.return_value = {"id": "vid_123", "status": "queued"}
            elif len(calls) == 2:
                resp.json.return_value = {"id": "vid_123", "status": "processing"}
            else:
                resp.json.return_value = {
                    "id": "vid_123",
                    "status": "completed",
                    "video_url": "https://cdn.example.invalid/demo.mp4",
                }
            return resp

        with patch("models_provider.impl.ainestra_model_provider.model.ttv.requests.request", side_effect=fake_request):
            video_url = ttv.generate_video("misty mountain sunrise")

        self.assertEqual(video_url, "https://cdn.example.invalid/demo.mp4")
        self.assertEqual(calls[0][0], "POST")
        self.assertEqual(calls[0][1], "https://api.ainestracloud.com/v1/videos")
        self.assertTrue(calls[0][2].get("Idempotency-Key"))
        self.assertEqual(calls[0][3]["model"], "seedance-2.0-mini-720p")
        self.assertEqual(calls[1][1], "https://api.ainestracloud.com/v1/videos/vid_123")

    def test_credential_rejects_blank_key_and_non_http_scheme(self):
        cred = self.provider.get_model_credential("LLM", "claude-sonnet-5-6")
        self.assertFalse(
            cred.is_valid(
                "LLM",
                "claude-sonnet-5-6",
                {"api_base": "https://api.ainestracloud.com/v1", "api_key": " "},
                {},
                self.provider,
            )
        )
        self.assertFalse(
            cred.is_valid(
                "LLM", "claude-sonnet-5-6", {"api_base": "file:///etc/passwd", "api_key": "k"}, {}, self.provider
            )
        )
        masked = cred.encryption_dict({"api_base": "https://api.ainestracloud.com/v1", "api_key": "secret-token"})
        self.assertEqual(masked["api_key"], "enc(12)")
