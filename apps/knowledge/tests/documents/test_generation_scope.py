import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import SimpleTestCase, TestCase
from django.urls import resolve
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIRequestFactory, force_authenticate

from common.auth.constants.permission_constants import PermissionConstants
from common.auth.struct.auth import Auth
from common.config.embedding_config import ModelManage
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.exception.app_exception import BadRequest400, NotFound404
from knowledge.models import Document, Knowledge, KnowledgeFolder, Paragraph
from knowledge.serializers.document import DocumentSerializers
from knowledge.serializers.knowledge import KnowledgeSerializer
from knowledge.serializers.paragraph import ParagraphSerializers
from knowledge.task.generate import generate_related_by_paragraph_id_list
from models_provider.impl.openai_model_provider.openai_model_provider import OpenAIModelProvider
from models_provider.models import Model


class ParagraphGenerationScopeTests(SimpleTestCase):
    @patch("knowledge.task.generate.get_llm_model")
    @patch("knowledge.task.generate.QuerySet")
    def test_incomplete_scope_stops_before_model_use(self, query, model):
        query.return_value.filter.return_value.count.return_value = 0
        generate_related_by_paragraph_id_list.run("doc", ["paragraph"], "model", {}, "", knowledge_id="knowledge")
        query.return_value.filter.assert_any_call(id__in=["paragraph"], document_id="doc", knowledge_id="knowledge")
        model.assert_not_called()


class RelatedQuestionModelTests(TestCase):
    def setUp(self):
        KnowledgeFolder.objects.get_or_create(id="default", defaults={"name": "Root"})
        knowledge = Knowledge.objects.create(name="Knowledge")
        document = Document.objects.create(knowledge=knowledge, name="Document", char_length=5)
        paragraph = Paragraph.objects.create(knowledge=knowledge, document=document, content="Hello")
        self.scope = {
            "workspace_id": knowledge.workspace_id,
            "knowledge_id": str(knowledge.pk),
            "document_id": str(document.pk),
            "user_id": str(uuid4()),
        }
        self.paragraph_ids = [str(paragraph.pk)]
        model = Model.objects.create(
            name="Shared",
            workspace_id="None",
            provider="model_openai_provider",
            model_name="gpt-4o",
            model_type="LLM",
            model_params_form=[
                {"field": "temperature", "default_value": 0.7},
                {"field": "max_tokens", "default_value": "256"},
                {"field": "base_url", "default_value": "https://invalid.example"},
            ],
        )
        self.model_id = str(model.pk)
        self.addCleanup(ModelManage.delete_key, self.model_id)
        self.grants = {model.pk}

        def authorized(models, workspace_id):
            self.assertEqual(workspace_id, knowledge.workspace_id)
            return models.filter(pk__in=self.grants)

        self.enterContext(patch.dict(DatabaseModelManage.model_dict, {"get_authorized_model": authorized}))
        self.payload = {
            "model_id": self.model_id,
            "model_params_setting": {
                "temperature": 0,
                "base_url": "https://override.invalid",
                "model_kwargs": {"base_url": "https://override.invalid"},
                "top_p": 0.1,
            },
            "prompt": "{data}",
        }

    def test_workspace_user_can_only_queue_configured_parameters_for_a_shared_model(self):
        knowledge_id = self.scope["knowledge_id"]
        path = f"/workspace/default/knowledge/{knowledge_id}/generate_related"
        request = APIRequestFactory().put(path, {**self.payload, "state_list": ["0"]}, format="json")
        grant = PermissionConstants.KNOWLEDGE_GENERATE.get_workspace_knowledge_permission()(request, self.scope)
        force_authenticate(
            request,
            user=SimpleNamespace(id=self.scope["user_id"], type="TEST"),
            token=Auth(roles={"USER:w:default"}, permissions={grant.get_resource_permission_key(None): grant.bit()}),
        )
        match = resolve(path, urlconf="knowledge.urls")
        with (
            patch("common.log.log.Log.save"),
            patch("knowledge.serializers.knowledge.ListenerManagement"),
            patch("knowledge.serializers.knowledge.generate_related_by_knowledge_id.delay") as enqueue,
        ):
            response = match.func(request, **match.kwargs)
        self.assertEqual(response.status_code, 200)
        enqueue.assert_called_once_with(
            knowledge_id, self.model_id, {"temperature": 0, "max_tokens": 256}, "{data}", ["0"]
        )

    def test_batch_generation_uses_the_same_allowed_parameters(self):
        expected = {"temperature": 0, "max_tokens": 256}
        document_id = self.scope["document_id"]
        knowledge_id = self.scope["knowledge_id"]
        with (
            patch("knowledge.serializers.document.ListenerManagement"),
            patch("knowledge.serializers.document.generate_related_by_document_id.delay") as enqueue,
        ):
            DocumentSerializers.BatchGenerateRelated(data=self.scope).batch_generate_related(
                {**self.payload, "document_id_list": [document_id], "state_list": ["0"]}
            )
            enqueue.assert_called_once_with(
                document_id, self.model_id, expected, "{data}", ["0"], knowledge_id=knowledge_id
            )
        with (
            patch("knowledge.serializers.paragraph.ListenerManagement"),
            patch("knowledge.serializers.paragraph.generate_related_by_paragraph_id_list.delay") as enqueue,
        ):
            ParagraphSerializers.Batch(data=self.scope).batch_generate_related(
                {**self.payload, "paragraph_id_list": self.paragraph_ids}
            )
            enqueue.assert_called_once_with(
                document_id, self.paragraph_ids, self.model_id, expected, "{data}", knowledge_id=knowledge_id
            )

    def test_invalid_parameters_and_revoked_grants_fail_before_status_updates(self):
        with (
            patch("knowledge.serializers.knowledge.ListenerManagement") as listener,
            patch("knowledge.serializers.knowledge.generate_related_by_knowledge_id.delay") as enqueue,
        ):
            operation = KnowledgeSerializer.Operate(data=self.scope)
            with self.assertRaises(ValidationError):
                operation.generate_related({**self.payload, "state_list": ["0"], "model_params_setting": ["invalid"]})
            Model.objects.filter(pk=self.model_id).update(model_type="EMBEDDING")
            with self.assertRaises(BadRequest400):
                operation.generate_related({**self.payload, "state_list": ["0"]})
            self.grants.clear()
            with self.assertRaises(NotFound404):
                operation.generate_related({**self.payload, "state_list": ["0"]})
            listener.update_status.assert_not_called()
            enqueue.assert_not_called()

    def test_local_model_uses_defaults_without_optional_settings_or_shared_model_support(self):
        Model.objects.filter(pk=self.model_id).update(workspace_id=self.scope["workspace_id"])
        with (
            patch.dict(DatabaseModelManage.model_dict, {"get_authorized_model": None}),
            patch("knowledge.serializers.knowledge.ListenerManagement"),
            patch("knowledge.serializers.knowledge.generate_related_by_knowledge_id.delay") as enqueue,
        ):
            KnowledgeSerializer.Operate(data=self.scope).generate_related(
                {"model_id": self.model_id, "prompt": "{data}", "state_list": ["0"]}
            )
        self.assertEqual(enqueue.call_args.args[2], {"temperature": 0.7, "max_tokens": 256})

    def test_worker_revalidates_previously_queued_settings_and_grants(self):
        def run_task():
            generate_related_by_paragraph_id_list.run(
                self.scope["document_id"],
                self.paragraph_ids,
                self.model_id,
                self.payload["model_params_setting"],
                "{data}",
                knowledge_id=self.scope["knowledge_id"],
            )

        credential = {"api_base": "https://configured.example/v1", "api_key": "test-only"}
        with (
            patch("knowledge.task.generate.ListenerManagement"),
            patch("knowledge.task.generate.page"),
            patch("models_provider.tools.get_provider", return_value=OpenAIModelProvider()),
            patch("models_provider.tools.rsa_long_decrypt", return_value=json.dumps(credential)),
            patch("models_provider.impl.openai_model_provider.model.llm.OpenAIChatModel") as client,
        ):
            run_task()
            client.assert_called_once()
            params = client.call_args.kwargs
            self.assertEqual(params["openai_api_base"], credential["api_base"])
            self.assertEqual(params["openai_api_key"], credential["api_key"])
            self.assertEqual(params["temperature"], 0)
            self.assertEqual(params["max_tokens"], 256)
            self.assertTrue({"base_url", "model_kwargs", "top_p"}.isdisjoint(params))
            self.grants.clear()
            with self.assertRaises(NotFound404):
                run_task()
            client.assert_called_once()
