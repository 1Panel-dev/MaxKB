import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.http import QueryDict
from django.test import SimpleTestCase, TestCase

from common.auth.constants.permission_constants import PermissionConstants
from common.auth.struct.auth import Auth
from common.exception.app_exception import AppUnauthorizedFailed, BadRequest400
from common.utils.rsa_util import rsa_long_encrypt
from models_provider.models import Model
from models_provider.views.provide import Provide


def request_with_params(**params):
    query_params = QueryDict(mutable=True)
    query_params.update(params)
    return SimpleNamespace(query_params=query_params)


def model_auth(model, permission):
    resolved = permission.get_workspace_model_permission()(
        None, {"workspace_id": model.workspace_id, "model_id": str(model.id)}
    )
    return Auth(
        roles=set(),
        permissions={resolved.get_resource_permission_key(resolved.resource_id): resolved.bit()},
    )


def system_auth(*permissions, roles=None):
    return Auth(
        roles=set(roles or ()),
        permissions={
            permission.value.get_resource_permission_key(None): permission.value.bit() for permission in permissions
        },
    )


def workspace_create_auth(workspace_id="default"):
    permission = PermissionConstants.MODEL_CREATE.get_workspace_permission()(None, {"workspace_id": workspace_id})
    return Auth(
        roles=set(),
        permissions={permission.get_resource_permission_key(None): permission.bit()},
    )


class ProvideParameterValidationTests(SimpleTestCase):
    def test_model_type_list_requires_provider(self):
        with self.assertRaises(BadRequest400):
            Provide.ModelTypeList().get(request_with_params())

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

        with (
            patch("models_provider.views.provide._require_model_edit_permission"),
            patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}),
        ):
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
            patch("models_provider.views.provide._require_model_edit_permission"),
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

    def test_model_list_post_rejects_missing_model_id(self):
        provider = MagicMock()
        provider.get_model_type_list.return_value = [{"value": "LLM"}]
        request = SimpleNamespace(
            auth=Auth(roles={"USER", "USER:w:default"}, permissions={}),
            data={
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {"api_base": "http://127.0.0.1:8000", "api_key": "secret"},
            },
        )

        with patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}):
            with self.assertRaises(AppUnauthorizedFailed):
                Provide.ModelList().post(request)

        provider.get_model_list.assert_not_called()

    def test_model_list_cache_post_rejects_missing_model_id_without_create_permission(self):
        request = SimpleNamespace(
            auth=Auth(roles={"USER", "USER:w:default"}, permissions={}),
            data={
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {"api_key": "secret"},
            },
        )

        with patch("models_provider.views.provide.get_cached_base_model_list") as get_cached_list:
            with self.assertRaises(AppUnauthorizedFailed):
                Provide.ModelListCache().post(request)

        get_cached_list.assert_not_called()

    def test_model_list_and_cache_allow_missing_model_id_with_create_permission(self):
        provider = MagicMock()
        provider.get_model_type_list.return_value = [{"value": "LLM"}]
        auth_options = (
            workspace_create_auth(),
            system_auth(PermissionConstants.SHARED_MODEL_CREATE),
            Auth(roles={"ADMIN"}, permissions={}),
        )
        for auth in auth_options:
            with self.subTest(auth=auth.roles or auth.permissions):
                provider.get_model_list.return_value = [{"name": "test-model"}]
                request = SimpleNamespace(
                    auth=auth,
                    data={
                        "provider": "test_provider",
                        "model_type": "LLM",
                        "credential": {"api_base": "https://api.example.com/v1", "api_key": "secret"},
                    },
                )
                with (
                    patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}),
                    patch("models_provider.views.provide.cache_base_model_list"),
                ):
                    response = Provide.ModelList().post(request)
                    self.assertEqual(200, response.status_code)
                with patch(
                    "models_provider.views.provide.get_cached_base_model_list",
                    return_value=[{"name": "test-model"}],
                ) as get_cached_list:
                    response = Provide.ModelListCache().post(request)
                    self.assertEqual(200, response.status_code)
                    get_cached_list.assert_called_once()
                provider.reset_mock()


class ProvideModelListCredentialTests(TestCase):
    def test_model_list_post_restores_masked_key_for_shared_model_editor(self):
        saved_credential = {
            "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "api_key": "sk-live-secret",
        }
        model = Model.objects.create(
            workspace_id="None",
            name="Shared Qwen",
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

        auth_options = (
            system_auth(PermissionConstants.SHARED_MODEL_EDIT),
            system_auth(roles={"ADMIN"}),
        )
        for auth in auth_options:
            with self.subTest(auth=auth.roles or auth.permissions):
                request = SimpleNamespace(
                    auth=auth,
                    data={
                        "model_id": str(model.id),
                        "provider": "test_provider",
                        "model_type": "LLM",
                        "credential": {
                            "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                            "api_key": "sk-li***************et",
                        },
                    },
                )

                with (
                    patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}),
                    patch("models_provider.views.provide.cache_base_model_list"),
                ):
                    response = Provide.ModelList().post(request)

                self.assertEqual(200, response.status_code)
                self.assertEqual("sk-live-secret", provider.get_model_list.call_args.kwargs["api_key"])
                provider.reset_mock()

    def test_model_list_post_restores_masked_key_for_system_resource_editor(self):
        saved_credential = {
            "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "api_key": "sk-live-secret",
        }
        model = Model.objects.create(
            workspace_id="workspace-id",
            name="Resource Qwen",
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
            auth=system_auth(PermissionConstants.RESOURCE_MODEL_EDIT),
            data={
                "model_id": str(model.id),
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {
                    "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                    "api_key": "sk-li***************et",
                },
            },
        )

        with (
            patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}),
            patch("models_provider.views.provide.cache_base_model_list"),
        ):
            response = Provide.ModelList().post(request)

        self.assertEqual(200, response.status_code)
        self.assertEqual("sk-live-secret", provider.get_model_list.call_args.kwargs["api_key"])

    def test_model_list_post_rejects_masked_credential_without_model_edit_permission(self):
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
        request = SimpleNamespace(
            auth=model_auth(model, PermissionConstants.MODEL_READ),
            data={
                "model_id": str(model.id),
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {
                    "api_base": "https://attacker.example.com/v1",
                    "api_key": "sk-li***************et",
                },
            },
        )

        with patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}):
            with self.assertRaises(AppUnauthorizedFailed):
                Provide.ModelList().post(request)

        provider.get_model_list.assert_not_called()

    def test_model_list_cache_post_rejects_model_without_edit_permission(self):
        model = Model.objects.create(
            workspace_id="workspace-id",
            name="Qwen",
            model_type="LLM",
            model_name="qwen-plus",
            provider="test_provider",
            credential=rsa_long_encrypt(json.dumps({"api_key": "sk-live-secret"})),
        )
        request = SimpleNamespace(
            auth=model_auth(model, PermissionConstants.MODEL_READ),
            data={
                "model_id": str(model.id),
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {"api_key": "sk-li***************et"},
            },
        )

        with patch("models_provider.views.provide.get_cached_base_model_list") as get_cached_list:
            with self.assertRaises(AppUnauthorizedFailed):
                Provide.ModelListCache().post(request)

        get_cached_list.assert_not_called()

    def test_model_list_cache_post_rejects_invalid_model_id(self):
        request = SimpleNamespace(
            auth=Auth(roles={"ADMIN"}, permissions=set()),
            data={
                "model_id": "not-a-uuid",
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {"api_key": "sk-live-secret"},
            },
        )

        with patch("models_provider.views.provide.get_cached_base_model_list") as get_cached_list:
            with self.assertRaises(AppUnauthorizedFailed):
                Provide.ModelListCache().post(request)

        get_cached_list.assert_not_called()

    def test_model_list_post_rejects_nonexistent_model_id(self):
        provider = MagicMock()
        provider.get_model_type_list.return_value = [{"value": "LLM"}]
        request = SimpleNamespace(
            auth=Auth(roles={"USER", "USER:w:default"}, permissions={}),
            data={
                "model_id": "00000000-0000-0000-0000-000000000000",
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {"api_base": "http://127.0.0.1:8000", "api_key": "secret"},
            },
        )

        with patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}):
            with self.assertRaises(AppUnauthorizedFailed):
                Provide.ModelList().post(request)

        provider.get_model_list.assert_not_called()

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
            auth=model_auth(model, PermissionConstants.MODEL_EDIT),
            data={
                "model_id": str(model.id),
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {
                    "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                    "api_key": "sk-li***************et",
                },
            },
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

    def test_model_list_post_does_not_restore_masked_key_for_changed_api_base(self):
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
            auth=model_auth(model, PermissionConstants.MODEL_EDIT),
            data={
                "model_id": str(model.id),
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {
                    "api_base": "https://attacker.example.com/v1",
                    "api_key": "sk-li***************et",
                },
            },
        )

        with (
            patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}),
            patch("models_provider.views.provide.cache_base_model_list"),
        ):
            response = Provide.ModelList().post(request)

        self.assertEqual(200, response.status_code)
        queried_credential = provider.get_model_list.call_args.kwargs["credential"]
        self.assertEqual("sk-li***************et", queried_credential["api_key"])
        self.assertEqual("https://attacker.example.com/v1", queried_credential["api_base"])
        self.assertEqual("sk-li***************et", provider.get_model_list.call_args.kwargs["api_key"])

    def test_model_list_post_does_not_restore_masked_key_for_changed_endpoint_alias(self):
        saved_credential = {
            "base_url": "https://api.example.com",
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
            {"field": "base_url", "label": "API URL", "required": True},
            {"field": "api_key", "label": "API Key", "required": True},
        ]
        provider.get_model_credential.return_value.encryption_dict.side_effect = lambda credential: {
            **credential,
            "api_key": "sk-li***************et",
        }
        provider.get_model_list.return_value = [{"name": "qwen-plus"}]
        request = SimpleNamespace(
            auth=model_auth(model, PermissionConstants.MODEL_EDIT),
            data={
                "model_id": str(model.id),
                "provider": "test_provider",
                "model_type": "LLM",
                "credential": {
                    "base_url": "https://attacker.example.com",
                    "api_key": "sk-li***************et",
                },
            },
        )

        with (
            patch("models_provider.views.provide.ModelProvideConstants", {"test_provider": provider}),
            patch("models_provider.views.provide.cache_base_model_list"),
        ):
            response = Provide.ModelList().post(request)

        self.assertEqual(200, response.status_code)
        queried_credential = provider.get_model_list.call_args.kwargs["credential"]
        self.assertEqual("sk-li***************et", queried_credential["api_key"])
        self.assertEqual("https://attacker.example.com", queried_credential["base_url"])
