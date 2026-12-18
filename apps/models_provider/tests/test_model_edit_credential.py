import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.test import SimpleTestCase, TestCase

from common.exception.app_exception import BadRequest400
from common.utils.common import encryption
from common.utils.rsa_util import rsa_long_decrypt, rsa_long_encrypt
from models_provider.constants.model_provider_constants import ModelProvideConstants
from models_provider.models import Model, Status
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

    def test_masked_secret_requires_the_full_saved_endpoint(self):
        model, provider = self._build_model_and_provider()
        source = {"api_base": "https://api.example.com/v1", "api_key": SOURCE_API_KEY}
        with (
            patch("models_provider.serializers.model_serializer.ModelProvideConstants", {"test_provider": provider}),
            patch("models_provider.serializers.model_serializer.rsa_long_decrypt", return_value=json.dumps(source)),
        ):
            for endpoint in (
                {},
                {"api_base": ""},
                {"base_url": source["api_base"]},
                {"api_base": source["api_base"], "host": "new.example"},
            ):
                with self.subTest(endpoint=endpoint), self.assertRaises(BadRequest400):
                    ModelSerializer.Edit(data={"credential": {**endpoint, "api_key": MASKED_API_KEY}}).is_valid(
                        model=model
                    )

    def test_changed_endpoint_rejects_any_remaining_masked_secret(self):
        model, provider = self._build_model_and_provider()
        source = {"server_url": "https://original.example", "api_key": SOURCE_API_KEY, "token": "stored-token"}
        provider.get_model_credential.return_value.encryption_dict.side_effect = lambda credential: {
            **credential,
            "api_key": MASKED_API_KEY,
            "token": "masked-token",
        }
        submitted = {"server_url": "https://new.example", "api_key": NEW_API_KEY, "token": "masked-token"}
        with (
            patch("models_provider.serializers.model_serializer.ModelProvideConstants", {"test_provider": provider}),
            patch("models_provider.serializers.model_serializer.rsa_long_decrypt", return_value=json.dumps(source)),
            self.assertRaises(BadRequest400),
        ):
            ModelSerializer.Edit(data={"credential": submitted}).is_valid(model=model)

    def test_xunfei_speech_models_mask_and_restore_both_password_fields(self):
        source = {
            "spark_api_url": "wss://speech.example/v1",
            "spark_app_id": "app",
            "spark_api_key": uuid4().hex,
            "spark_api_secret": uuid4().hex,
        }
        passwords = {"spark_api_key", "spark_api_secret"}
        model, _ = self._build_model_and_provider()
        model.provider = "model_xf_provider"
        for model.model_type, model.model_name in (
            ("STT", "iat"),
            ("STT", "slm"),
            ("TTS", "tts"),
            ("TTS", "tts-super-humanoid"),
            ("TTS", "default"),
        ):
            with (
                self.subTest(model=model.model_name),
                patch("models_provider.serializers.model_serializer.rsa_long_decrypt", return_value=json.dumps(source)),
            ):
                masked = ModelSerializer.model_to_dict(model)["credential"]
                self.assertEqual(masked, {**source, **{field: encryption(source[field]) for field in passwords}})
                restored, form, _ = ModelSerializer.Edit(data={"credential": masked}).is_valid(model=model)
                self.assertEqual(restored, source)
                self.assertEqual(
                    {field["field"] for field in form.to_form_list() if field["input_type"] == "PasswordInput"},
                    passwords,
                )
                for field in passwords:
                    changed = {**masked, "spark_api_url": "wss://new.example/v1", field: uuid4().hex}
                    with self.assertRaises(BadRequest400):
                        ModelSerializer.Edit(data={"credential": changed}).is_valid(model=model)

    def test_xinference_reranker_without_a_key_never_sends_a_placeholder(self):
        model, _ = self._build_model_and_provider()
        model.provider = "model_xinference_provider"
        model.model_type = "RERANKER"
        model.model_name = "bce-reranker-base_v1"
        for optional in ({}, {"api_key": None}, {"api_key": ""}):
            source = {"server_url": "https://original.example", **optional}
            with (
                self.subTest(optional=optional),
                patch("models_provider.serializers.model_serializer.rsa_long_decrypt", return_value=json.dumps(source)),
            ):
                detail = ModelSerializer.model_to_dict(model)["credential"]
                self.assertEqual(detail, source)
                for url in (source["server_url"], "https://new.example"):
                    submitted = {**detail, "server_url": url}
                    restored, _, _ = ModelSerializer.Edit(data={"credential": submitted}).is_valid(model=model)
                    self.assertEqual(restored, submitted)


class WorkspaceModelEditTests(TestCase):
    def setUp(self):
        self.saved = {"api_base": "https://original.example/v1", "api_key": uuid4().hex}
        self.model = Model.objects.create(
            name="Workspace model",
            model_type="LLM",
            model_name="gpt-4o",
            provider="model_openai_provider",
            credential=rsa_long_encrypt(json.dumps(self.saved)),
            model_params_form=[],
        )
        self.serializer = ModelSerializer.Operate(data={"id": self.model.pk, "workspace_id": self.model.workspace_id})
        self.validate = self.enterContext(
            patch.object(ModelProvideConstants[self.model.provider], "is_valid_credential")
        )
        self.enterContext(patch("models_provider.serializers.model_serializer.ModelManage.delete_key"))

    def test_credential_only_update_validates_the_stored_model(self):
        submitted = {**self.saved, "api_key": encryption(self.saved["api_key"])}
        result = self.serializer.edit({"credential": submitted}, user_id=str(uuid4()))
        self.validate.assert_called_once_with("LLM", "gpt-4o", self.saved, {}, raise_exception=True)
        self.assertEqual(result["credential"], submitted)
        self.model.refresh_from_db()
        self.assertEqual(json.loads(rsa_long_decrypt(self.model.credential)), self.saved)

    def test_rename_during_download_does_not_revalidate_or_restart_the_download(self):
        Model.objects.filter(pk=self.model.pk).update(status=Status.DOWNLOAD)
        with patch("models_provider.serializers.model_serializer.threading.Thread") as thread:
            self.serializer.edit({"name": "Renamed"}, user_id=str(uuid4()))
        self.validate.assert_not_called()
        thread.assert_not_called()
        original = self.model.credential
        self.model.refresh_from_db()
        self.assertEqual(self.model.name, "Renamed")
        self.assertEqual(self.model.credential, original)
