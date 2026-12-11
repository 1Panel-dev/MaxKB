import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from common.exception.app_exception import BadRequest400
from models_provider.serializers.model_serializer import ModelSerializer


SOURCE_API_KEY = "sk-source-secret"
MASKED_API_KEY = "sk-source***************cret"
NEW_API_KEY = "sk-new-secret"


class ModelEditCredentialTests(SimpleTestCase):
    @staticmethod
    def _build_model_and_provider():
        model = SimpleNamespace(
            id="model-id",
            workspace_id="workspace-a",
            name="Model endpoint change",
            status="SUCCESS",
            model_type="LLM",
            model_name="gpt-4o",
            provider="test_provider",
            credential="encrypted-credential",
            meta={},
            user=None,
        )
        provider = MagicMock()
        provider.get_model_type_list.return_value = [{"value": "LLM"}]
        provider.get_model_credential.return_value.encryption_dict.side_effect = lambda credential: {
            **credential,
            "api_key": MASKED_API_KEY,
        }
        return model, provider

    def test_rejects_masked_secret_when_endpoint_changes(self):
        source_credential = {
            "api_base": "https://api.example.com/v1",
            "api_key": SOURCE_API_KEY,
        }
        model, provider = self._build_model_and_provider()
        serializer = ModelSerializer.Edit(
            data={
                "credential": {
                    "api_base": "https://attacker.example/v1",
                    "api_key": MASKED_API_KEY,
                }
            }
        )

        with (
            patch("models_provider.serializers.model_serializer.ModelProvideConstants", {"test_provider": provider}),
            patch(
                "models_provider.serializers.model_serializer.rsa_long_decrypt",
                return_value=json.dumps(source_credential),
            ),
            self.assertRaises(BadRequest400),
        ):
            serializer.is_valid(model=model)

        provider.is_valid_credential.assert_not_called()

    def test_allows_endpoint_change_with_reentered_secret(self):
        source_credential = {
            "api_base": "https://api.example.com/v1",
            "api_key": SOURCE_API_KEY,
        }
        model, provider = self._build_model_and_provider()
        serializer = ModelSerializer.Edit(
            data={
                "credential": {
                    "api_base": "https://new-api.example.com/v1",
                    "api_key": NEW_API_KEY,
                }
            }
        )

        with (
            patch("models_provider.serializers.model_serializer.ModelProvideConstants", {"test_provider": provider}),
            patch(
                "models_provider.serializers.model_serializer.rsa_long_decrypt",
                return_value=json.dumps(source_credential),
            ),
        ):
            credential, _, _ = serializer.is_valid(model=model)

        self.assertEqual("https://new-api.example.com/v1", credential["api_base"])
        self.assertEqual(NEW_API_KEY, credential["api_key"])

    def test_allows_masked_secret_when_endpoint_is_unchanged(self):
        source_credential = {
            "api_base": "https://api.example.com/v1",
            "api_key": SOURCE_API_KEY,
        }
        model, provider = self._build_model_and_provider()
        serializer = ModelSerializer.Edit(
            data={
                "credential": {
                    "api_base": "https://api.example.com/v1",
                    "api_key": MASKED_API_KEY,
                }
            }
        )

        with (
            patch("models_provider.serializers.model_serializer.ModelProvideConstants", {"test_provider": provider}),
            patch(
                "models_provider.serializers.model_serializer.rsa_long_decrypt",
                return_value=json.dumps(source_credential),
            ),
        ):
            credential, _, _ = serializer.is_valid(model=model)

        self.assertEqual("https://api.example.com/v1", credential["api_base"])
        self.assertEqual(SOURCE_API_KEY, credential["api_key"])

    def test_rejects_masked_secret_when_endpoint_alias_changes(self):
        source_credential = {
            "server_url": "https://api.example.com",
            "api_key": SOURCE_API_KEY,
        }
        model, provider = self._build_model_and_provider()
        serializer = ModelSerializer.Edit(
            data={
                "credential": {
                    "server_url": "https://attacker.example",
                    "api_key": MASKED_API_KEY,
                }
            }
        )

        with (
            patch("models_provider.serializers.model_serializer.ModelProvideConstants", {"test_provider": provider}),
            patch(
                "models_provider.serializers.model_serializer.rsa_long_decrypt",
                return_value=json.dumps(source_credential),
            ),
            self.assertRaises(BadRequest400),
        ):
            serializer.is_valid(model=model)

        provider.is_valid_credential.assert_not_called()
