import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.http import QueryDict
from django.test import SimpleTestCase, TestCase

from common.exception.app_exception import BadRequest400
from common.utils.rsa_util import rsa_long_encrypt
from models_provider.constants.model_provider_constants import ModelProvideConstants
from models_provider.models import Model
from models_provider.views.provide import Provide


def request_with_params(**params):
    query_params = QueryDict(mutable=True)
    query_params.update(params)
    return SimpleNamespace(query_params=query_params)


class ProvideParameterValidationTests(SimpleTestCase):
    def test_model_type_list_requires_provider(self):
        with self.assertRaises(BadRequest400):
            Provide.ModelTypeList().get(request_with_params())

    def test_provider_list_filters_without_instantiating_providers(self):
        with patch.object(
            type(ModelProvideConstants),
            "__getitem__",
            side_effect=AssertionError("provider implementations should not be loaded"),
        ):
            response = Provide().get(request_with_params(model_type="EMBEDDING"))

        providers = json.loads(response.content)["data"]
        self.assertEqual(
            [
                "model_azure_provider",
                "model_qianfan_provider",
                "model_ollama_provider",
                "model_openai_provider",
                "model_docker_ai_provider",
                "model_xf_provider",
                "model_gemini_provider",
                "model_volcanic_engine_provider",
                "model_tencent_provider",
                "model_aws_bedrock_provider",
                "model_local_provider",
                "model_xinference_provider",
                "model_vllm_provider",
                "aliyun_bai_lian_model_provider",
                "model_siliconCloud_provider",
                "model_regolo_provider",
            ],
            [provider["provider"] for provider in providers],
        )

    def test_model_params_form_requires_all_query_parameters(self):
        request = request_with_params(provider="model_openai_provider", model_type="LLM")

        with self.assertRaises(BadRequest400):
            Provide.ModelParamsForm().get(request)

    def test_model_form_requires_all_query_parameters(self):
        request = request_with_params(provider="model_openai_provider", model_name="gpt-4o")

        with self.assertRaises(BadRequest400):
            Provide.ModelForm().get(request)

    def test_model_form_allows_empty_model_name(self):
        provider = MagicMock()
        provider.get_model_credential.return_value.to_form_list.return_value = [{"field": "api_key"}]
        request = request_with_params(
            provider="test_provider",
            model_type="LLM",
            model_name="",
        )

        with patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}):
            response = Provide.ModelForm().get(request)

        self.assertEqual(200, response.status_code)
        provider.get_model_credential.assert_called_once_with("LLM", "")

    def test_unknown_provider_is_bad_request(self):
        requests = (
            (Provide.ModelTypeList(), request_with_params(provider="missing")),
            (Provide.ModelList(), request_with_params(provider="missing", model_type="LLM")),
            (
                Provide.ModelParamsForm(),
                request_with_params(provider="missing", model_type="LLM", model_name="missing"),
            ),
            (
                Provide.ModelForm(),
                request_with_params(provider="missing", model_type="LLM", model_name="missing"),
            ),
        )

        for view, request in requests:
            with self.subTest(view=view.__class__.__name__), self.assertRaises(BadRequest400):
                view.get(request)

    def test_model_list_requires_provider_and_model_type(self):
        requests = (
            request_with_params(model_type="LLM"),
            request_with_params(provider="model_openai_provider"),
        )

        for request in requests:
            with self.subTest(params=request), self.assertRaises(BadRequest400):
                Provide.ModelList().get(request)

    def test_model_list_rejects_invalid_model_type(self):
        provider = MagicMock()
        provider.get_model_type_list.return_value = [{"value": "LLM"}]

        with patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}):
            with self.assertRaises(BadRequest400):
                Provide.ModelList().get(request_with_params(provider="test_provider", model_type="INVALID"))

    def test_model_list_returns_provider_models(self):
        provider = MagicMock()
        provider.get_model_type_list.return_value = [{"value": "LLM"}]
        provider.get_model_list.return_value = [{"name": "test-model"}]

        with patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}):
            response = Provide.ModelList().get(request_with_params(provider="test_provider", model_type="LLM"))

        self.assertEqual(200, response.status_code)
        provider.get_model_list.assert_called_once_with(
            "LLM",
            api_key=None,
            api_base=None,
            credential=None,
        )

    def test_model_list_post_requires_provider_credential_fields(self):
        provider = MagicMock()
        provider.get_model_type_list.return_value = [{"value": "EMBEDDING"}]
        provider.get_model_credential.return_value.to_form_list.return_value = [
            {"field": "api_base", "label": "API URL", "required": True},
            {"field": "api_key", "label": "API Key", "required": True},
        ]
        request = SimpleNamespace(
            data={
                "provider": "test_provider",
                "model_type": "EMBEDDING",
                "credential": {"api_base": " ", "api_key": ""},
            }
        )

        with patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}):
            with self.assertRaises(BadRequest400) as context:
                Provide.ModelList().post(request)

        self.assertIn("API URL", str(context.exception.message))
        self.assertIn("API Key", str(context.exception.message))
        provider.get_model_list.assert_not_called()

    def test_model_list_post_queries_with_provider_credential_fields(self):
        provider = MagicMock()
        provider.get_model_type_list.return_value = [{"value": "EMBEDDING"}]
        provider.get_model_credential.return_value.to_form_list.return_value = [
            {"field": "api_base", "label": "API URL", "required": True},
            {"field": "api_key", "label": "API Key", "required": True},
        ]
        provider.get_model_list.return_value = [{"name": "text-embedding-3-small"}]
        request = SimpleNamespace(
            data={
                "provider": "test_provider",
                "model_type": "EMBEDDING",
                "credential": {"api_base": "https://api.example.com/v1", "api_key": "secret"},
            }
        )

        with (
            patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}),
            patch("models_provider.views.provide.cache_base_model_list") as cache_model_list,
        ):
            response = Provide.ModelList().post(request)

        self.assertEqual(200, response.status_code)
        provider.get_model_list.assert_called_once_with(
            "EMBEDDING",
            api_key="secret",
            api_base="https://api.example.com/v1",
            credential={"api_base": "https://api.example.com/v1", "api_key": "secret"},
            allow_builtin_fallback=False,
        )
        cache_model_list.assert_called_once()


class ProvideModelListCredentialTests(TestCase):
    def test_model_list_post_uses_saved_credential_for_masked_edit_values(self):
        saved_credential = {
            "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "api_key": "sk-live-secret",
        }
        model = Model.objects.create(
            workspace_id="workspace-id",
            name="Qwen",
            model_type="LLM",
            model_name="qwen-plus",
            provider="test_provider",
            credential=rsa_long_encrypt(json.dumps(saved_credential)),
        )
        provider = MagicMock()
        provider.get_model_type_list.return_value = [{"value": "LLM"}]
        provider.get_model_credential.return_value.to_form_list.return_value = [
            {"field": "api_base", "label": "API URL", "required": True},
            {"field": "api_key", "label": "API Key", "required": True},
        ]
        provider.get_model_credential.return_value.encryption_dict.side_effect = lambda credential: {
            **credential,
            "api_key": "sk-li***************et",
        }
        provider.get_model_list.return_value = [{"name": "qwen-plus"}]
        request = SimpleNamespace(
            data={
                "model_id": str(model.id),
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {
                    "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                    "api_key": "sk-li***************et",
                },
            }
        )
        request.data["api_key"] = request.data["credential"]["api_key"]

        with (
            patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}),
            patch("models_provider.views.provide.cache_base_model_list") as cache_model_list,
        ):
            response = Provide.ModelList().post(request)

        self.assertEqual(200, response.status_code)
        queried_credential = provider.get_model_list.call_args.kwargs["credential"]
        self.assertEqual("sk-live-secret", queried_credential["api_key"])
        self.assertEqual("sk-live-secret", provider.get_model_list.call_args.kwargs["api_key"])
        self.assertEqual("sk-live-secret", cache_model_list.call_args.args[2])
