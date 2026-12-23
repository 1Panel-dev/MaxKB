import json
from unittest.mock import Mock, patch

from django.test import TestCase

from common.config.embedding_config import ModelManage
from common.utils.rsa_util import rsa_long_encrypt
from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.models import Model
from models_provider.tools import get_model_instance_by_model_workspace_id


class _UncachedModel:
    @staticmethod
    def is_cache_model():
        return False


class ModelCacheInvalidationTests(TestCase):
    def setUp(self):
        ModelManage.cache.clear()

    def tearDown(self):
        ModelManage.cache.clear()

    def test_cache_matches_effective_settings_and_saved_credentials(self):
        model = Model.objects.create(
            name="Shared client",
            model_type="LLM",
            model_params_form=[{"field": "temperature", "default_value": 0.7}],
        )
        model_id = str(model.pk)

        def load(**params):
            return get_model_instance_by_model_workspace_id(model_id, model.workspace_id, **params)

        def create_client(*args, **kwargs):
            client = Mock()
            client.is_cache_model.return_value = True
            return client

        with patch("models_provider.tools.get_model", side_effect=create_client) as create:
            first = load(temperature=0.7, base_url="https://override.invalid")
            create.assert_called_once_with(model, temperature=0.7)
            self.assertIs(first, load())
            second = load(temperature=0.2)
            self.assertIsNot(first, second)
            Model.objects.filter(pk=model.pk).update(credential="rotated")
            rotated = load(temperature=0.2)
            self.assertIsNot(second, rotated)
            ModelManage.delete_key(model_id)
            self.assertIsNot(rotated, load(temperature=0.2))

    def test_noncacheable_models_are_recreated_for_identical_settings(self):
        first = ModelManage.get_model("model", lambda _: _UncachedModel(), config_key="same")
        second = ModelManage.get_model("model", lambda _: _UncachedModel(), config_key="same")
        self.assertIsNot(first, second)

    def test_optional_params_cannot_override_client_configuration(self):
        reserved = (
            "base_url",
            "api_base",
            "openai_api_base",
            "anthropic_api_url",
            "azure_endpoint",
            "api_key",
            "openai_api_key",
            "anthropic_api_key",
            "openai_proxy",
            "default_headers",
            "http_client",
            "client_options",
            "http_options",
            "model_kwargs",
            "model_id",
            "streaming",
        )
        allowed = {"temperature": 0, "max_tokens": 128, "request_timeout": 5, "max_retries": 0}
        self.assertEqual(
            MaxKBBaseModel.filter_optional_params({**dict.fromkeys(reserved, "ignored"), **allowed}), allowed
        )

    def test_runtime_uses_credential_saved_by_another_process(self):
        workspace_id = "credential-refresh"
        old_credential = {"auth_value": "before-rotation"}
        new_credential = {"auth_value": "after-rotation"}
        model = Model.objects.create(
            workspace_id=workspace_id,
            name="Qwen VL",
            model_type="LLM",
            model_name="qwen-vl-max",
            provider="aliyun_bai_lian_model_provider",
            credential=rsa_long_encrypt(json.dumps(old_credential)),
        )
        received_credentials = []
        provider = Mock()

        def create_model(_model_type, _model_name, credential, **_kwargs):
            received_credentials.append(credential)
            return _UncachedModel()

        provider.get_model.side_effect = create_model

        with (
            patch("models_provider.tools.get_provider", return_value=provider),
            patch("models_provider.tools.connection.close"),
        ):
            get_model_instance_by_model_workspace_id(str(model.id), workspace_id)

            Model.objects.filter(id=model.id).update(credential=rsa_long_encrypt(json.dumps(new_credential)))

            get_model_instance_by_model_workspace_id(str(model.id), workspace_id)

        self.assertEqual(received_credentials, [old_credential, new_credential])

    def test_runtime_model_param_named_model_is_forwarded(self):
        workspace_id = "realtime-stt"
        model = Model.objects.create(
            workspace_id=workspace_id,
            name="Seed ASR Realtime",
            model_type="STT",
            model_name="seed-asr-realtime-2.0",
            provider="volcanic_engine_model_provider",
            credential=rsa_long_encrypt("{}"),
            model_params_form=[{"field": "model", "default_value": "seed-asr-realtime-2.0"}],
        )
        received_params = []
        provider = Mock()

        def create_model(_model_type, _model_name, _credential, **kwargs):
            received_params.append(kwargs)
            return _UncachedModel()

        provider.get_model.side_effect = create_model

        with (
            patch("models_provider.tools.get_provider", return_value=provider),
            patch("models_provider.tools.connection.close"),
        ):
            get_model_instance_by_model_workspace_id(
                str(model.id),
                workspace_id,
                model="seed-asr-realtime-2.0",
            )

        self.assertEqual(received_params[0]["model"], "seed-asr-realtime-2.0")
