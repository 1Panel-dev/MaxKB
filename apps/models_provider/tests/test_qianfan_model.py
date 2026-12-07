# coding=utf-8
from unittest.mock import MagicMock, Mock, patch

from django.test import SimpleTestCase
from langchain_core.messages import HumanMessage

from common.exception.app_exception import AppApiException
from models_provider.base_model_provider import ModelTypeConst
from models_provider.impl.qianfan_model_provider.credential.llm import QianfanLLMModelCredential
from models_provider.impl.qianfan_model_provider.model.image import QianfanVisionModel
from models_provider.impl.qianfan_model_provider.model.llm import QianfanChatModel
from models_provider.impl.qianfan_model_provider.qianfan_model_provider import QianfanModelProvider

CRED = {"api_base": "https://qianfan.baidubce.com/v2", "api_key": "sk-test"}


class QianfanModelConstructionTests(SimpleTestCase):
    def test_client_params_are_not_sent_in_request_body(self):
        for model_class in (QianfanChatModel, QianfanVisionModel):
            with self.subTest(model=model_class.__name__):
                model = model_class.new_instance(
                    "LLM",
                    "ernie-5.1",
                    CRED,
                    temperature=0.95,
                    max_tokens=1,
                    request_timeout=5.0,
                    max_retries=0,
                )

                # 客户端配置项应真正作用于 OpenAI 客户端
                self.assertEqual(5.0, model.request_timeout)
                self.assertEqual(0, model.max_retries)

                # 且不应混入接口请求体
                self.assertNotIn("request_timeout", model.extra_body)
                self.assertNotIn("max_retries", model.extra_body)

                payload = model._get_request_payload([HumanMessage(content="1")])
                self.assertNotIn("request_timeout", payload)
                self.assertNotIn("max_retries", payload)


class QianfanLLMCredentialTests(SimpleTestCase):
    def _mock_provider(self, model):
        provider = MagicMock()
        provider.get_model.return_value = model
        return provider

    def test_validation_propagates_provider_error_message(self):
        model = MagicMock()
        model.invoke.side_effect = RuntimeError("Error code: 500 - {'error': {'code': 'internal_error'}}")

        credential = QianfanLLMModelCredential()
        with self.assertRaises(AppApiException) as raised:
            credential.is_valid(
                "LLM",
                "ernie-5.1",
                CRED,
                {"temperature": 0.95},
                self._mock_provider(model),
                raise_exception=True,
            )

        self.assertIn("Error code: 500 - {'error': {'code': 'internal_error'}}", raised.exception.message)

    def test_validation_returns_false_when_not_raising(self):
        model = MagicMock()
        model.invoke.side_effect = RuntimeError("boom")

        credential = QianfanLLMModelCredential()
        result = credential.is_valid(
            "LLM",
            "ernie-5.1",
            CRED,
            {"temperature": 0.95},
            self._mock_provider(model),
            raise_exception=False,
        )

        self.assertFalse(result)


class QianfanDynamicModelTests(SimpleTestCase):
    def test_type_field_classification_takes_priority(self):
        provider = QianfanModelProvider()
        cases = [
            (
                "embeddings",
                {"input_modalities": ["text"], "output_modalities": ["embedding"]},
                ModelTypeConst.EMBEDDING,
            ),
            ("rerank", {}, ModelTypeConst.RERANKER),
            (
                "text2image",
                {"input_modalities": ["text"], "output_modalities": ["image"]},
                ModelTypeConst.TTI,
            ),
            (
                "image2image",
                {"input_modalities": ["image"], "output_modalities": ["image"]},
                ModelTypeConst.TTI,
            ),
            (
                "text2video",
                {"input_modalities": ["text"], "output_modalities": ["video"]},
                ModelTypeConst.TTV,
            ),
            (
                "image2video",
                {"input_modalities": ["image"], "output_modalities": ["video"]},
                ModelTypeConst.ITV,
            ),
            (
                "chat",
                {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
                ModelTypeConst.IMAGE,
            ),
            (
                "chat",
                {"input_modalities": ["text"], "output_modalities": ["text"]},
                ModelTypeConst.LLM,
            ),
        ]

        for qianfan_type, architecture, expected in cases:
            with self.subTest(qianfan_type=qianfan_type):
                item = {"id": "opaque-model", "type": qianfan_type, "architecture": architecture}
                self.assertEqual(expected, provider.classify_dynamic_item(item))

    def test_nested_architecture_modalities_list_non_builtin_vision_model(self):
        api_base = "https://qianfan-architecture-test.example.com/v2"
        items = [
            {
                "id": "internvl3-38b",
                "object": "model",
                "type": "chat",
                "architecture": {
                    "modality": "text+image->text",
                    "input_modalities": ["text", "image"],
                    "output_modalities": ["text"],
                },
            }
        ]

        def fake_get(url, headers=None, timeout=None, **kwargs):
            response = Mock()
            response.status_code = 200
            response.json.return_value = {"object": "list", "data": items}
            return response

        provider = QianfanModelProvider()
        with patch("models_provider.base_model_provider.requests.get", side_effect=fake_get):
            vision_models = provider.get_model_list(
                "IMAGE", api_key="[API_KEY]", api_base=api_base, allow_builtin_fallback=False
            )
            llm_models = provider.get_model_list(
                "LLM", api_key="[API_KEY]", api_base=api_base, allow_builtin_fallback=False
            )

        self.assertIn("internvl3-38b", {model["name"] for model in vision_models})
        self.assertNotIn("internvl3-38b", {model["name"] for model in llm_models})
