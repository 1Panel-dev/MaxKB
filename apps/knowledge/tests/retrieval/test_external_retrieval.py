import json
import os
import shlex
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import resolve
from rest_framework.exceptions import ValidationError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from common.auth.constants.permission_constants import PermissionConstants
from chat.mcp import knowledge as knowledge_mcp
from chat.views.v3 import knowledge as views
from knowledge.models import (
    Document,
    DocumentResourceType,
    Knowledge,
    KnowledgeType,
    Paragraph,
    ParagraphAsset,
    Problem,
    ProblemParagraphMapping,
    SourceType,
)
from knowledge.serializers.external_retrieval import (
    ExternalServiceSerializer,
    ExternalServiceSettings,
    RetrievalRequest,
    service_settings,
)
from knowledge.services import external_retrieval as core
from knowledge.services import retrieval_access as access

KID = "10000000-0000-0000-0000-000000000001"
DID = "20000000-0000-0000-0000-000000000001"
PID = "30000000-0000-0000-0000-000000000001"
UID = "40000000-0000-0000-0000-000000000001"
KEY = "50000000-0000-0000-0000-000000000001"


def knowledge(**settings):
    meta = {"authentication": settings.pop("authentication")} if "authentication" in settings else {}
    return SimpleNamespace(
        id=KID,
        name="manual",
        desc="",
        workspace_id="default",
        type=KnowledgeType.BASE,
        external_service=settings,
        meta=meta,
    )


class RetrievalSettingsTests(SimpleTestCase):
    def test_external_service_defaults_to_disabled(self):
        self.assertEqual(Knowledge().external_service, {"enabled": False})
        self.assertFalse(service_settings(knowledge())["enabled"])
        self.assertNotIn("authentication", service_settings(Knowledge()))

    def test_only_external_service_enabled_can_be_changed(self):
        self.assertTrue(ExternalServiceSettings(data={"enabled": True}).is_valid())
        for data in (
            {},
            [],
            {"knowledge_id": KID},
            {"authentication": True},
            {"enabled": True, "authentication": False},
        ):
            self.assertFalse(ExternalServiceSettings(data=data).is_valid())

    def test_invalid_fields_produce_serializable_validation_errors(self):
        for serializer_class, data in (
            (ExternalServiceSettings, {"knowledge_id": KID}),
            (ExternalServiceSettings, []),
            (RetrievalRequest, {"query_text": 5}),
            (RetrievalRequest, {"query_text": "hello", "user_id": UID}),
        ):
            with self.subTest(serializer=serializer_class.__name__, data=data):
                serializer = serializer_class(data=data)
                with self.assertRaises(ValidationError):
                    serializer.is_valid(raise_exception=True)
                self.assertIsInstance(json.loads(json.dumps(serializer.errors)), dict)

    def test_enabling_external_service_preserves_knowledge_authorization(self):
        item = knowledge(authentication=True)
        item.save = Mock()
        serializer = ExternalServiceSerializer(data={"workspace_id": "default", "knowledge_id": KID})
        with patch.object(serializer, "get_knowledge", return_value=item) as get_knowledge:
            # Exercise the update without opening a database transaction in this isolated unit test.
            update = ExternalServiceSerializer.update_settings.__wrapped__
            settings = update(serializer, {"enabled": True})
            self.assertEqual(item.external_service, {"enabled": True})
            self.assertEqual(item.meta, {"authentication": True})
            self.assertTrue(settings["enabled"])
            self.assertNotIn("authentication", settings)
            get_knowledge.assert_called_once_with(lock=True)
            self.assertIn("Authorization: Bearer <CHAT_USER_API_KEY>", settings["api_example"])
            self.assertEqual(
                settings["mcp_config"][f"knowledge_{KID}"]["headers"]["Authorization"], "Bearer <CHAT_USER_API_KEY>"
            )
        item.save.assert_called_with(update_fields=["external_service"])

    @patch("knowledge.serializers.external_retrieval.Knowledge.objects")
    def test_settings_cannot_cross_workspace_boundary(self, manager):
        from common.exception.app_exception import NotFound404

        manager.all.return_value.filter.return_value.first.return_value = None
        serializer = ExternalServiceSerializer(data={"workspace_id": "other", "knowledge_id": KID})
        with self.assertRaises(NotFound404):
            serializer.get_settings()
        manager.all.return_value.filter.assert_called_once_with(id=UUID(KID), workspace_id="other")

    def test_request_validation(self):
        self.assertTrue(RetrievalRequest(data={"query_text": "hello"}).is_valid())
        for extra in (
            {"query_text": 5},
            {"query_text": " "},
            {"query_text": "x" * 8001},
            {"top_number": 0},
            {"top_number": 51},
            {"similarity": float("nan")},
            {"knowledge_id": KID},
            {"user_id": UID},
            {"debug": True},
            {"search_mode": "bad"},
        ):
            with self.subTest(extra=extra):
                self.assertFalse(RetrievalRequest(data={"query_text": "hello", **extra}).is_valid())

    def test_config_uses_deployment_prefix_and_key_placeholder(self):
        with patch("knowledge.serializers.external_retrieval.CONFIG.get_chat_path", return_value="/custom/chat"):
            settings = service_settings(
                knowledge(authentication=True), RequestFactory().get("/", HTTP_HOST="testserver")
            )
        self.assertIn("/custom/chat/api/v3/knowledge/", settings["api_url"])
        connection = settings["mcp_config"][f"knowledge_{KID}"]
        self.assertEqual(connection["transport"], "streamable_http")
        self.assertEqual(connection["headers"]["Authorization"], "Bearer <CHAT_USER_API_KEY>")
        self.assertEqual(
            service_settings(knowledge())["mcp_config"][f"knowledge_{KID}"]["headers"]["Authorization"],
            "Bearer <CHAT_USER_API_KEY>",
        )

    def test_api_example_is_a_complete_curl_request_for_both_authentication_modes(self):
        request = RequestFactory().get("/", HTTP_HOST="testserver", secure=True)
        for authentication in (False, True):
            with (
                self.subTest(authentication=authentication),
                patch("knowledge.serializers.external_retrieval.CONFIG.get_chat_path", return_value="/custom/chat"),
            ):
                settings = service_settings(knowledge(authentication=authentication), request)
                arguments = shlex.split(settings["api_example"].replace("\\\n", ""))
                self.assertEqual(arguments[:4], ["curl", "-X", "POST", settings["api_url"]])
                self.assertEqual(settings["api_url"], f"https://testserver/custom/chat/api/v3/knowledge/{KID}/retrieve")
                headers = [arguments[index + 1] for index, value in enumerate(arguments) if value == "-H"]
                self.assertIn("Content-Type: application/json", headers)
                self.assertIn("Authorization: Bearer <CHAT_USER_API_KEY>", headers)
                self.assertEqual(
                    settings["mcp_config"][f"knowledge_{KID}"]["headers"]["Authorization"],
                    "Bearer <CHAT_USER_API_KEY>",
                )
                data = json.loads(arguments[arguments.index("-d") + 1])
                self.assertTrue(RetrievalRequest(data=data).is_valid())
                self.assertEqual(data["image_list"], [])
                self.assertIn('"file_id"', settings["api_example"])
                self.assertEqual(data["search_mode"], "embedding")

    def test_routes_resolve_to_knowledge_and_preserve_application_mcp(self):
        self.assertIs(resolve(f"/chat/api/v3/knowledge/{KID}/mcp").func, views.knowledge_mcp_view)
        self.assertIs(resolve(f"/chat/api/v3/knowledge/{KID}/retrieve").func, views.retrieve_view)
        self.assertEqual(
            resolve(f"/admin/api/workspace/default/knowledge/{KID}/external_service").kwargs["workspace_id"], "default"
        )
        self.assertEqual(resolve("/chat/api/v3/mcp").func.__module__, "chat.views.v3.mcp")
        self.assertIs(resolve("/chat/api/v3/knowledge_mcp").func, views.knowledge_global_mcp_view)


class RetrievalAccessTests(SimpleTestCase):
    def setUp(self):
        self.key = SimpleNamespace(id=KEY, user_id=UID, is_active=True, user=SimpleNamespace(is_active=True))
        self.portal = patch.object(access, "get_portal_setting", return_value=True).start()
        self.addCleanup(patch.stopall)

    @patch.object(access, "QuerySet")
    def test_existing_api_key_uses_original_secret_without_writes(self, queryset):
        queryset.return_value.select_related.return_value.filter.return_value.first.return_value = self.key
        raw = "0123456789abcdef0123456789abcdef"
        self.assertEqual(access.authenticate_key("Bearer " + raw), access.RetrievalIdentity(UID, KEY))
        queryset.return_value.select_related.return_value.filter.assert_called_once_with(secret_key=raw)
        queryset.return_value.update.assert_not_called()

    def test_invalid_credentials_never_become_anonymous(self):
        self.assertIsNone(access.authenticate_key(None).user_id)
        for header in ("", "Basic x", "Bearer short", "Bearer a b"):
            with self.assertRaises(access.RetrievalError):
                access.authenticate_key(header)
        for key in (
            None,
            SimpleNamespace(**{**vars(self.key), "is_active": False}),
            SimpleNamespace(**{**vars(self.key), "user": SimpleNamespace(is_active=False)}),
        ):
            with self.assertRaises(access.RetrievalError):
                access.key_identity(key)

    @patch.object(access, "QuerySet")
    def test_refresh_rechecks_revoked_key(self, queryset):
        queryset.return_value.select_related.return_value.filter.return_value.first.return_value = None
        with self.assertRaises(access.RetrievalError):
            access.refresh_identity(access.RetrievalIdentity(UID, KEY))
        queryset.return_value.select_related.return_value.filter.assert_called_once_with(id=KEY)

    @patch.object(access, "authorized_ids", return_value={KID})
    @patch.object(access, "QuerySet")
    def test_external_switch_and_authorization_matrix(self, queryset, authorized):
        for enabled, authentication in ((False, False), (False, True), (True, False), (True, True)):
            queryset.return_value.filter.return_value.first.return_value = knowledge(
                enabled=enabled, authentication=authentication
            )
            for identity in (
                access.RetrievalIdentity(),
                access.RetrievalIdentity(UID),
                access.RetrievalIdentity(api_key_id=KEY),
                access.RetrievalIdentity(admin_user_id=UID),
                access.identity_from_server(UID, "ANONYMOUS_USER"),
                access.RetrievalIdentity(UID, KEY),
            ):
                with self.subTest(enabled=enabled, authentication=authentication, identity=identity):
                    authorized.reset_mock()
                    denied = not enabled or not (identity.user_id and identity.api_key_id)
                    if denied:
                        with self.assertRaises(access.RetrievalError) as error:
                            access.authorize_external(KID, identity)
                        self.assertEqual(error.exception.status, 404 if not enabled else 401)
                        authorized.assert_not_called()
                    else:
                        self.assertEqual(access.authorize_external(KID, identity).id, KID)
                        if authentication:
                            authorized.assert_called_once_with(UID, [KID])
                        else:
                            authorized.assert_not_called()
        authorized.return_value = set()
        with self.assertRaises(access.RetrievalError) as error:
            access.authorize_external(KID, access.RetrievalIdentity(UID, KEY))
        self.assertEqual(error.exception.status, 403)

    @patch.object(access, "QuerySet")
    def test_portal_switch_disables_external_retrieval(self, queryset):
        self.portal.return_value = False
        with self.assertRaises(access.RetrievalError) as error:
            access.authorize_external(KID, access.RetrievalIdentity(UID, KEY))
        self.assertEqual((error.exception.code, error.exception.status), ("api_disabled", 403))
        self.portal.assert_called_once_with("enable_knowledge_base_api")
        queryset.assert_not_called()

    @patch.object(access.DatabaseModelManage, "get_model", return_value=None)
    @patch.object(access, "QuerySet")
    def test_missing_handler_or_inactive_user_denies(self, queryset, handler):
        queryset.return_value.filter.return_value.exists.return_value = True
        self.assertEqual(access.authorized_ids(UID, [KID]), set())
        handler.return_value = lambda *a: [KID]
        queryset.return_value.filter.return_value.exists.return_value = False
        self.assertEqual(access.authorized_ids(UID, [KID]), set())

    @patch.object(access, "authorized_ids", return_value={KID})
    @patch.object(access, "QuerySet")
    def test_workflow_checks_grants_only_when_enabled_in_metadata(self, queryset, authorized):
        item = knowledge(enabled=True)
        item.external_service["authentication"] = True
        queryset.return_value.filter.return_value = [item]
        self.assertEqual(access.filter_workflow_knowledge([KID], {}), [KID])
        identity = access.identity_from_server(UID, "CHAT_USER")
        self.assertEqual(
            access.filter_workflow_knowledge(
                [KID], {"chat_user_id": UID, "chat_user_type": "CHAT_USER", "retrieval_identity": identity}
            ),
            [KID],
        )
        authorized.assert_not_called()
        queryset.return_value.filter.return_value = [knowledge(enabled=False, authentication=True)]
        self.assertEqual(access.filter_workflow_knowledge([KID], {"retrieval_identity": identity}), [KID])
        authorized.return_value = set()
        self.assertEqual(
            access.filter_workflow_knowledge(
                [KID], {"form_data": {"asker": {"id": UID}}, "retrieval_identity": {"user_id": UID}}
            ),
            [],
        )
        authorized.assert_called_with(None, [KID])
        queryset.return_value.filter.return_value = [knowledge(authentication=False)]
        self.assertEqual(access.filter_workflow_knowledge([KID], {}), [KID])

    @patch.object(access, "authorized_ids", return_value={KID})
    @patch.object(access, "QuerySet")
    def test_anonymous_session_only_reaches_knowledge_without_authentication(self, queryset, authorized):
        identity = access.identity_from_server(UID, "ANONYMOUS_USER")
        self.assertIsNone(identity.user_id)
        for enabled in (False, True):
            for authentication in (False, True):
                with self.subTest(enabled=enabled, authentication=authentication):
                    authorized.reset_mock()
                    authorized.return_value = set()
                    queryset.return_value.filter.return_value = [
                        knowledge(enabled=enabled, authentication=authentication)
                    ]
                    self.assertEqual(
                        access.filter_workflow_knowledge([KID, "missing-knowledge"], {"retrieval_identity": identity}),
                        [] if authentication else [KID],
                    )
                    if authentication:
                        authorized.assert_called_once_with(None, [KID])
                    else:
                        authorized.assert_not_called()

    @patch.object(access, "authorized_ids", return_value=set())
    @patch.object(access, "QuerySet")
    def test_untrusted_anonymous_fields_do_not_bypass_knowledge_authorization(self, queryset, authorized):
        queryset.return_value.filter.return_value = [knowledge(authentication=True)]
        for identity in (
            None,
            {"is_anonymous": True},
            access.identity_from_server(None, "ANONYMOUS_USER"),
            access.identity_from_server(UID, "CHAT_USER"),
            access.identity_from_server(UID, "APPLICATION_API_KEY"),
        ):
            with self.subTest(identity=identity):
                self.assertEqual(
                    access.filter_workflow_knowledge(
                        [KID],
                        {
                            "retrieval_identity": identity,
                            "chat_user_type": "ANONYMOUS_USER",
                            "form_data": {"asker": {"id": UID, "is_anonymous": True}},
                        },
                    ),
                    [],
                )

    def test_child_tools_cannot_override_trusted_identity(self):
        parent = {
            "retrieval_identity": access.identity_from_server(UID, "CHAT_USER"),
            "workspace_id": "default",
            "debug": False,
        }
        child = {
            "retrieval_identity": {"admin_user_id": UID},
            "debug": True,
            **access.inherited_retrieval_context(parent),
        }
        self.assertEqual(child["retrieval_identity"].user_id, UID)
        self.assertFalse(child["debug"])
        self.assertIsNone(access.identity_from_server(UID, "APPLICATION_API_KEY", True).admin_user_id)

    @patch.object(access, "authorized_ids", return_value=set())
    @patch.object(access, "QuerySet")
    def test_anonymous_restriction_is_inherited_by_nested_tools(self, queryset, authorized):
        open_item = SimpleNamespace(**{**vars(knowledge(authentication=False)), "id": DID})
        queryset.return_value.filter.return_value = [knowledge(authentication=True), open_item]
        parent = {"retrieval_identity": access.identity_from_server(UID, "ANONYMOUS_USER")}
        child = {"retrieval_identity": {"user_id": UID}, **access.inherited_retrieval_context(parent)}
        self.assertEqual(access.filter_workflow_knowledge([KID, DID], child), [DID])
        authorized.assert_called_once_with(None, [KID])

    @patch("oss.serializers.file._check_workspace_resource_permission")
    @patch("common.auth.handle.impl.user_token.get_auth")
    @patch.object(access, "QuerySet")
    def test_admin_debug_uses_resource_permissions(self, queryset, get_auth, check):
        from common.exception.app_exception import AppUnauthorizedFailed

        queryset.return_value.filter.return_value.first.return_value = SimpleNamespace(id=UID)
        self.assertEqual(access.filter_admin_knowledge([knowledge()], UID), [KID])
        self.assertEqual(check.call_args.kwargs["read_permission"], PermissionConstants.KNOWLEDGE_READ.value)
        check.side_effect = AppUnauthorizedFailed(403, "denied")
        self.assertEqual(access.filter_admin_knowledge([knowledge()], UID), [])


class RetrievalCoreTests(SimpleTestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.authorize = self.stack.enter_context(
            patch.object(core, "authorize_external", return_value=knowledge(enabled=True))
        )
        self.stack.enter_context(patch.object(core, "refresh_identity", side_effect=lambda i: i))
        self.model = self.stack.enter_context(patch.object(core, "get_embedding_model_by_knowledge_id"))
        self.vector = self.stack.enter_context(patch.object(core.VectorStore, "get_embedding_vector"))
        self.documents = self.stack.enter_context(patch.object(core.Document, "objects"))
        self.paragraphs = self.stack.enter_context(patch.object(core.Paragraph, "objects"))
        self.paragraphs.select_related.return_value.only.return_value = self.paragraphs.select_related.return_value
        self.paragraphs.select_related.return_value.exclude.return_value = self.paragraphs.select_related.return_value
        self.paragraphs.select_related.return_value.filter.return_value = [
            SimpleNamespace(
                id=PID,
                document_id=DID,
                knowledge_id=KID,
                title="title",
                content="answer",
                document=SimpleNamespace(name="document", resource_type=DocumentResourceType.DOCUMENT, meta={}),
            )
        ]
        self.match = {"paragraph_id": PID, "source_type": SourceType.PARAGRAPH, "source_id": PID, "similarity": 0.9}
        self.vector.return_value.hit_test.return_value = [self.match]
        self.stats = self.stack.enter_context(patch.object(core, "record_recall_safely"))

    def retrieve(self, **data):
        return core.retrieve(KID, access.RetrievalIdentity(), {"query_text": "hello", **data})

    def test_keyword_search_and_scoped_citations(self):
        with patch.object(core, "release_connection_before_wait") as release:
            result = self.retrieve(search_mode="keywords")
        release.assert_not_called()
        self.model.assert_not_called()
        self.assertEqual(result["hits"][0]["citation"]["document_name"], "document")
        self.assertEqual(result["hits"][0]["knowledge_type"], KnowledgeType.BASE)
        self.assertEqual(result["hits"][0]["document_resource_type"], DocumentResourceType.DOCUMENT)
        self.assertIsNone(result["hits"][0]["document_image_id"])
        self.assertEqual(self.vector.return_value.hit_test.call_args.args[1], [KID])
        self.paragraphs.select_related.return_value.filter.assert_called_once_with(
            id__in=[PID], knowledge_id=KID, document__knowledge_id=KID, is_active=True, document__is_active=True
        )
        self.stats.assert_called_once_with([self.match])

    def test_image_document_text_hit_returns_original_image_id(self):
        paragraph = self.paragraphs.select_related.return_value.filter.return_value[0]
        paragraph.document.resource_type = DocumentResourceType.IMAGE
        paragraph.document.meta = {"source_file_id": "original-image-file"}
        self.authorize.return_value.type = KnowledgeType.WORKFLOW

        result = self.retrieve()

        self.assertEqual(result["hits"][0]["knowledge_type"], KnowledgeType.WORKFLOW)
        self.assertEqual(result["hits"][0]["document_resource_type"], DocumentResourceType.IMAGE)
        self.assertEqual(result["hits"][0]["document_image_id"], "original-image-file")

    def test_stale_foreign_or_inactive_paragraph_not_returned(self):
        self.paragraphs.select_related.return_value.filter.return_value = []
        self.assertEqual(self.retrieve()["hits"], [])
        self.stats.assert_called_once_with([])

    def test_foreign_source_not_returned_or_counted(self):
        self.match["source_id"] = DID
        self.assertEqual(self.retrieve()["hits"], [])
        self.stats.assert_called_once_with([])

    def test_revoke_or_close_while_model_runs_discards_result(self):
        self.authorize.side_effect = [knowledge(), access.RetrievalError("access_denied", "denied", 403)]
        with patch.object(core, "release_connection_before_wait") as release, self.assertRaises(access.RetrievalError):
            self.retrieve()
        release.assert_called_once_with()
        self.stats.assert_not_called()


class RetrievalSourceTests(TestCase):
    def setUp(self):
        self.kb = Knowledge.objects.create(name="manual")
        self.doc = Document.objects.create(knowledge=self.kb, name="guide", char_length=100)
        self.problem = Problem.objects.create(knowledge=self.kb, content="question")
        self.vector = self.enterContext(patch.object(core.VectorStore, "get_embedding_vector")).return_value
        self.stats = self.enterContext(patch.object(core, "record_recall_safely"))
        self.enterContext(patch.object(core, "authorize_external", return_value=self.kb))

    def source_hit(self, kind):
        paragraph = Paragraph.objects.create(knowledge=self.kb, document=self.doc, content="answer")
        fields = dict(knowledge=self.kb, document=self.doc, paragraph=paragraph)
        if kind == SourceType.PROBLEM:
            source = ProblemParagraphMapping.objects.create(problem=self.problem, **fields)
        else:
            source = ParagraphAsset.objects.create(file_id=uuid4(), **fields)
        return {"paragraph_id": str(paragraph.id), "source_type": kind.value, "source_id": str(source.id)}

    def retrieve(self, matches, queries):
        self.vector.hit_test.return_value = matches
        # Inactive documents, joined paragraphs and at most one lookup for each referenced source type.
        with self.assertNumQueries(queries):
            return core.retrieve(
                str(self.kb.id), access.RetrievalIdentity(), {"query_text": "text", "search_mode": "keywords"}
            )["hits"]

    def test_problem_only_retrieval_uses_one_mapping_query_and_no_asset_query(self):
        matches = [self.source_hit(SourceType.PROBLEM) for _ in range(5)]
        hits = self.retrieve(matches, queries=3)
        self.assertEqual([hit["source_id"] for hit in hits], [hit["source_id"] for hit in matches])

    def test_problem_and_image_sources_are_batched_and_keep_retrieval_order(self):
        problems = [self.source_hit(SourceType.PROBLEM) for _ in range(3)]
        images = [self.source_hit(SourceType.IMAGE) for _ in range(2)]
        expected = [images[1], problems[2], images[0], problems[0], problems[1]]
        hits = self.retrieve([*expected, images[1]], queries=4)
        self.assertEqual([hit["source_id"] for hit in hits], [hit["source_id"] for hit in expected])
        self.assertTrue(all(hit["citation"]["document_name"] == "guide" for hit in hits))
        self.stats.assert_called_once_with(expected)

    def test_mismatched_and_missing_sources_do_not_hide_a_later_valid_hit(self):
        first = self.source_hit(SourceType.PROBLEM)
        second = self.source_hit(SourceType.IMAGE)
        wrong_doc = self.source_hit(SourceType.PROBLEM)
        wrong_kb = self.source_hit(SourceType.IMAGE)
        ProblemParagraphMapping.objects.filter(id=wrong_doc["source_id"]).update(document_id=uuid4())
        ParagraphAsset.objects.filter(id=wrong_kb["source_id"]).update(knowledge_id=uuid4())
        matches = [
            {**first, "paragraph_id": second["paragraph_id"]},
            {**second, "source_id": str(uuid4())},
            wrong_doc,
            wrong_kb,
            first,
            second,
        ]
        hits = self.retrieve(matches, queries=4)
        self.assertEqual([hit["source_id"] for hit in hits], [first["source_id"], second["source_id"]])
        self.stats.assert_called_once_with([first, second])


class RetrievalAuthenticationTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(access, "get_portal_setting", return_value=True))
        queryset = self.stack.enter_context(patch.object(access, "QuerySet"))
        self.item = knowledge(enabled=True)
        queryset.return_value.filter.return_value.first.return_value = self.item
        self.key_query = queryset.return_value.select_related.return_value.filter.return_value
        self.key_query.first.return_value = SimpleNamespace(
            id=KEY, user_id=UID, is_active=True, user=SimpleNamespace(is_active=True)
        )
        self.authorized = self.stack.enter_context(patch.object(access, "authorized_ids", return_value=set()))
        output = {"knowledge_id": KID, "hits": []}
        self.rest = self.stack.enter_context(patch.object(views, "retrieve", return_value=output))
        self.mcp = self.stack.enter_context(patch.object(knowledge_mcp, "retrieve", return_value=output))

    def responses(self, authorization=None):
        headers = {"HTTP_AUTHORIZATION": authorization} if authorization is not None else {}
        request = self.factory.post("/retrieve", {"query_text": "hello"}, content_type="application/json", **headers)
        yield views.retrieve_view(request, KID)
        for method, params in (
            (
                "initialize",
                {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
            ),
            ("ping", {}),
            ("tools/list", {}),
            ("tools/call", {"name": f"knowledge_{KID}", "arguments": {"query_text": "hello"}}),
        ):
            request = self.factory.post(
                "/mcp",
                {"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                content_type="application/json",
                HTTP_ACCEPT="application/json, text/event-stream",
                **headers,
            )
            yield views.knowledge_mcp_view(request, KID)

    def test_missing_or_malformed_key_is_rejected_in_all_authorization_modes(self):
        for settings in ({}, {"authentication": False}, {"authentication": True}):
            self.item.meta = settings
            for header in (None, "", "Basic invalid", "Bearer short"):
                with self.subTest(settings=settings, header=header):
                    for response in self.responses(header):
                        self.assertEqual(response.status_code, 401)
                        self.assertEqual(response["WWW-Authenticate"], "Bearer")
                        self.assertEqual(response["Cache-Control"], "no-store")
                        expected = "authentication_required" if header is None else "invalid_api_key"
                        self.assertEqual(json.loads(response.content)["error"]["code"], expected)
        self.authorized.assert_not_called()
        self.rest.assert_not_called()
        self.mcp.assert_not_called()

    def test_unknown_disabled_keys_and_disabled_users_are_always_rejected(self):
        key = self.key_query.first.return_value
        for authentication in (False, True):
            self.item.meta["authentication"] = authentication
            for invalid_key in (
                None,
                SimpleNamespace(**{**vars(key), "is_active": False}),
                SimpleNamespace(**{**vars(key), "user": SimpleNamespace(is_active=False)}),
            ):
                with self.subTest(authentication=authentication, key=invalid_key):
                    self.key_query.first.return_value = invalid_key
                    for response in self.responses("Bearer " + KEY):
                        self.assertEqual(response.status_code, 401)
                        self.assertEqual(json.loads(response.content)["error"]["code"], "invalid_api_key")
        self.authorized.assert_not_called()
        self.rest.assert_not_called()
        self.mcp.assert_not_called()

    def test_valid_key_requires_knowledge_permission_only_when_authorization_is_enabled(self):
        for settings in ({}, {"authentication": False}, {"authentication": True}):
            self.item.meta = settings
            for granted in (False, True):
                with self.subTest(settings=settings, granted=granted):
                    self.authorized.return_value = {KID} if granted else set()
                    self.authorized.reset_mock()
                    self.rest.reset_mock()
                    self.mcp.reset_mock()
                    denied = settings.get("authentication", False) and not granted
                    for response in self.responses("Bearer " + KEY):
                        self.assertEqual(response.status_code, 403 if denied else 200)
                        if denied:
                            self.assertEqual(json.loads(response.content)["error"]["code"], "access_denied")
                    if denied:
                        self.rest.assert_not_called()
                        self.mcp.assert_not_called()
                    else:
                        self.rest.assert_called_once_with(
                            KID, access.RetrievalIdentity(UID, KEY), {"query_text": "hello"}
                        )
                        self.mcp.assert_called_once_with(
                            KID, access.RetrievalIdentity(UID, KEY), {"query_text": "hello"}
                        )
                    if not settings.get("authentication", False):
                        self.authorized.assert_not_called()


class RetrievalTransportTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.auth = self.stack.enter_context(
            patch.object(views, "authenticate_key", return_value=access.RetrievalIdentity(UID, KEY))
        )
        self.authorize = self.stack.enter_context(
            patch.object(views, "authorize_external", return_value=knowledge(enabled=True))
        )
        self.output = {
            "knowledge_id": KID,
            "hits": [
                {
                    "content": "answer",
                    "knowledge_type": KnowledgeType.BASE,
                    "document_resource_type": DocumentResourceType.IMAGE,
                    "document_image_id": "original-image-file",
                }
            ],
        }
        self.rest = self.stack.enter_context(patch.object(views, "retrieve", return_value=self.output))
        self.mcp = self.stack.enter_context(patch("chat.mcp.knowledge.retrieve", return_value=self.output))

    def rpc(self, data, **headers):
        request = self.factory.post(
            "/mcp",
            json.dumps(data),
            content_type="application/json",
            HTTP_ACCEPT="application/json, text/event-stream",
            **headers,
        )
        return views.knowledge_mcp_view(request, KID)

    def test_rest_mcp_share_retrieval_output(self):
        rest = views.retrieve_view(
            self.factory.post("/retrieve", '{"query_text":"hello"}', content_type="application/json"), KID
        )
        mcp = self.rpc(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": f"knowledge_{KID}", "arguments": {"query_text": "hello"}},
            }
        )
        self.assertEqual(json.loads(json.loads(mcp.content)["result"]["content"][0]["text"]), json.loads(rest.content))
        self.assertEqual(rest["Cache-Control"], "no-store")

    def test_notifications_do_not_execute_tools(self):
        response = self.rpc({"jsonrpc": "2.0", "method": "tools/call", "params": {"name": f"knowledge_{KID}"}})
        self.assertEqual(response.status_code, 202)
        self.mcp.assert_not_called()

    def test_mcp_rechecks_auth_on_every_request(self):
        self.assertEqual(self.rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).status_code, 200)
        self.auth.side_effect = access.RetrievalError("invalid_api_key", "Invalid API key.", 401)
        with self.assertNoLogs("max_kb", level="ERROR"):
            response = self.rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["WWW-Authenticate"], "Bearer")

    def test_mcp_pool_timeout_logs_only_safe_diagnostics(self):
        self.auth.side_effect = PoolTimeout("private connection details")
        with self.assertLogs("max_kb", level="ERROR") as logs:
            response = self.rpc(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"query_text": "private query"}},
                HTTP_AUTHORIZATION="Bearer private-key",
            )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            json.loads(response.content),
            {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": "Knowledge retrieval failed."}},
        )
        (record,) = logs.records
        self.assertIsNone(record.exc_info)
        self.assertRegex(
            record.getMessage(),
            rf"^Knowledge MCP HTTP 503 pid={os.getpid()} stage=read_request error=sqlalchemy\.exc\.TimeoutError elapsed_ms=\d+$",
        )

    def test_protocol_validation(self):
        for data, code in (
            ([], -32600),
            ({"jsonrpc": "2.0", "method": "ping", "id": True}, -32600),
            ({"jsonrpc": "2.0", "method": "unknown", "id": 1}, -32601),
            ({"jsonrpc": "2.0", "method": "initialize", "id": 1}, -32602),
        ):
            self.assertEqual(json.loads(self.rpc(data).content)["error"]["code"], code)
        self.assertEqual(
            self.rpc({"jsonrpc": "2.0", "method": "ping", "id": 1}, HTTP_MCP_PROTOCOL_VERSION="bad").status_code, 400
        )

    def test_origin_size_content_type_and_method(self):
        self.assertEqual(self.rpc({}, HTTP_ORIGIN="https://foreign.example").status_code, 403)
        for request, status in (
            (self.factory.post("/", "x" * 65537, content_type="application/json"), 413),
            (self.factory.post("/", "{}", content_type="text/plain"), 415),
            (self.factory.get("/"), 405),
        ):
            self.assertEqual(views.retrieve_view(request, KID).status_code, status)

    def test_errors_do_not_leak_provider_details(self):
        self.rest.side_effect = RuntimeError("private credentials")
        response = views.retrieve_view(
            self.factory.post("/", '{"query_text":"hello"}', content_type="application/json"), KID
        )
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"private", response.content)
        self.mcp.side_effect = RuntimeError("private credentials")
        with self.assertLogs("max_kb", level="ERROR") as logs:
            response = self.rpc(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": f"knowledge_{KID}"}}
            )
        (record,) = logs.records
        self.assertIsNone(record.exc_info)
        self.assertRegex(
            record.getMessage(),
            rf"^Knowledge MCP tool error pid={os.getpid()} stage=retrieve error=builtins\.RuntimeError elapsed_ms=\d+$",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(json.loads(response.content)["result"]["isError"])
        self.assertNotIn(b"private", response.content)

    async def test_real_mcp_sdk_initialize_discover_and_call(self):
        import httpx
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        async def dispatch(request):
            django_request = self.factory.generic(
                request.method, "/mcp", request.content, content_type="application/json", headers=dict(request.headers)
            )
            response = views.knowledge_mcp_view(django_request, KID)
            return httpx.Response(response.status_code, headers=dict(response.headers), content=response.content)

        async with httpx.AsyncClient(transport=httpx.MockTransport(dispatch)) as client:
            async with streamable_http_client("http://testserver/mcp", http_client=client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    initialized = await session.initialize()
                    self.assertEqual(initialized.serverInfo.name, "maxkb-knowledge-mcp")
                    tools = await session.list_tools()
                    self.assertEqual(tools.tools[0].name, f"knowledge_{KID}")
                    for arguments in ({"query_text": "hello"}, {"image_list": [{"file_id": DID}]}):
                        result = await session.call_tool(tools.tools[0].name, arguments)
                        self.assertEqual(json.loads(result.content[0].text), self.output)
                        self.mcp.assert_called_with(KID, access.RetrievalIdentity(UID, KEY), arguments)


class KnowledgeMCPToolResultTests(SimpleTestCase):
    def call(self, side_effect):
        handler = knowledge_mcp.KnowledgeMCPToolHandler(knowledge(enabled=True), access.RetrievalIdentity())
        with patch.object(knowledge_mcp, "retrieve", side_effect=side_effect):
            return handler.call_tool({"name": f"knowledge_{KID}", "arguments": {"query": "x"}})

    def test_invalid_arguments_and_revoked_access_are_tool_errors_with_reason(self):
        result = self.call(ValidationError({"query_text": ["This field is required."]}))
        self.assertTrue(result["isError"])
        self.assertIn("query_text", result["content"][0]["text"])
        result = self.call(access.RetrievalError("access_denied", "Knowledge access denied.", 403))
        self.assertEqual(result, {"isError": True, "content": [{"type": "text", "text": "Knowledge access denied."}]})

    def test_description_includes_knowledge_desc(self):
        item = SimpleNamespace(**{**vars(knowledge(enabled=True)), "desc": "产品手册"})
        handler = knowledge_mcp.KnowledgeMCPToolHandler(item, access.RetrievalIdentity())
        self.assertEqual(handler.list_tools()["tools"][0]["description"], "检索知识库：manual\n产品手册")


class GlobalKnowledgeMCPTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.identity = access.RetrievalIdentity(user_id=UID, api_key_id=KEY)
        self.handler = knowledge_mcp.ChatUserKnowledgeMCPToolHandler(self.identity)
        self.portal = patch.object(access, "get_portal_setting", return_value=True).start()
        self.addCleanup(patch.stopall)

    def rpc(self, data, **headers):
        request = self.factory.post(
            "/knowledge_mcp",
            json.dumps(data),
            content_type="application/json",
            HTTP_ACCEPT="application/json, text/event-stream",
            **headers,
        )
        return views.knowledge_global_mcp_view(request)

    def test_requires_chat_user_api_key(self):
        with patch.object(views, "authenticate_key", return_value=access.RetrievalIdentity()):
            response = self.rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["WWW-Authenticate"], "Bearer")

    def test_lists_tools_with_api_key(self):
        with patch.object(views, "authenticate_key", return_value=self.identity) as authenticate:
            response = self.rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, HTTP_AUTHORIZATION="Bearer k")
        authenticate.assert_called_once_with("Bearer k")
        tools = json.loads(response.content)["result"]["tools"]
        self.assertEqual([tool["name"] for tool in tools], ["list_knowledge", "search_knowledge"])
        self.assertEqual(tools[1]["inputSchema"]["required"], ["knowledge_id"])
        self.assertIn("image_list", tools[1]["inputSchema"]["properties"])

    def test_global_mcp_dispatch_failure_preserves_id_without_logging_it(self):
        with (
            patch.object(views, "authenticate_key", return_value=self.identity),
            patch.object(
                knowledge_mcp.ChatUserKnowledgeMCPToolHandler, "list_tools", side_effect=RuntimeError("private")
            ),
            self.assertLogs("max_kb", level="ERROR") as logs,
        ):
            response = self.rpc({"jsonrpc": "2.0", "id": "private-id", "method": "tools/list"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(json.loads(response.content)["id"], "private-id")
        self.assertIn("stage=dispatch error=builtins.RuntimeError", logs.output[0])
        self.assertNotIn("private", logs.output[0])

    def test_rejects_foreign_origin(self):
        response = self.rpc({"jsonrpc": "2.0", "id": 1, "method": "ping"}, HTTP_ORIGIN="https://foreign.example")
        self.assertEqual(response.status_code, 403)

    def test_portal_switch_disables_global_mcp(self):
        self.portal.return_value = False
        with patch.object(views, "authenticate_key", return_value=self.identity) as authenticate:
            response = self.rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, HTTP_AUTHORIZATION="Bearer k")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(json.loads(response.content)["error"]["code"], "api_disabled")
        authenticate.assert_not_called()

    def test_list_knowledge_includes_public_and_authorized(self):
        items = [
            SimpleNamespace(id="k-public", name="a", desc=None, external_service={"enabled": True}, meta={}),
            SimpleNamespace(
                id="k-granted", name="b", desc="d", external_service={"enabled": True}, meta={"authentication": True}
            ),
            SimpleNamespace(
                id="k-denied", name="c", desc="", external_service={"enabled": True}, meta={"authentication": True}
            ),
        ]
        with (
            patch.object(knowledge_mcp, "QuerySet") as query_set,
            patch.object(knowledge_mcp, "authorized_ids", return_value={"k-granted"}) as authorized,
        ):
            query_set.return_value.filter.return_value.order_by.return_value = items
            result = self.handler.call_tool({"name": "list_knowledge"})

        query_set.return_value.filter.assert_called_once_with(external_service__enabled=True)
        authorized.assert_called_once_with(UID, ["k-granted", "k-denied"])
        self.assertEqual(
            result["structuredContent"]["knowledge"],
            [
                {"knowledge_id": "k-public", "name": "a", "desc": ""},
                {"knowledge_id": "k-granted", "name": "b", "desc": "d"},
            ],
        )

    def test_search_knowledge_retrieves_with_full_identity(self):
        output = {"knowledge_id": KID, "hits": []}
        with patch.object(knowledge_mcp, "retrieve", return_value=output) as retrieve:
            result = self.handler.call_tool(
                {"name": "search_knowledge", "arguments": {"knowledge_id": KID, "query_text": "hello"}}
            )
        retrieve.assert_called_once_with(KID, self.identity, {"query_text": "hello"})
        self.assertEqual(result["structuredContent"], output)

    def test_search_knowledge_errors_are_tool_errors(self):
        result = self.handler.call_tool({"name": "search_knowledge", "arguments": {"knowledge_id": "bad"}})
        self.assertTrue(result["isError"])
        with patch.object(
            knowledge_mcp,
            "retrieve",
            side_effect=access.RetrievalError("access_denied", "Knowledge access denied.", 403),
        ):
            result = self.handler.call_tool(
                {"name": "search_knowledge", "arguments": {"knowledge_id": KID, "query_text": "x"}}
            )
        self.assertEqual(result["content"][0]["text"], "Knowledge access denied.")
        with self.assertRaises(ValidationError):
            self.handler.call_tool({"name": "agent_x"})
