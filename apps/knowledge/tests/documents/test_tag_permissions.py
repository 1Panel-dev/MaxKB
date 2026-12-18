import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.urls import resolve
from rest_framework.test import APIRequestFactory, force_authenticate

from common.auth.constants.permission_constants import PermissionConstants as P
from common.auth.struct.auth import Auth
from common.database_model_manage.database_model_manage import DatabaseModelManage
from knowledge.models import Document, DocumentTag, Knowledge, KnowledgeFolder, KnowledgeScope, Tag


class WorkspaceTagPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        KnowledgeFolder.objects.get_or_create(id="default", defaults={"name": "Root"})
        cls.allowed = Knowledge.objects.create(name="Allowed")
        cls.hidden = Knowledge.objects.create(name="Hidden")
        cls.other = Knowledge.objects.create(name="Other", workspace_id="other")
        cls.shared = Knowledge.objects.create(name="Shared", scope=KnowledgeScope.SHARED)
        for knowledge in (cls.allowed, cls.hidden, cls.other, cls.shared):
            Tag.objects.create(knowledge=knowledge, key="Category", value=knowledge.name)

    def setUp(self):
        self.enterContext(patch("common.log.log.Log.save"))
        self.enterContext(patch.dict(DatabaseModelManage.model_dict, {"get_authorized_knowledge": None}))
        self.auth = Auth(roles={"USER:w:default"}, permissions={})

    def grant(self, permission, knowledge):
        grant = permission.get_workspace_knowledge_permission()(
            None, {"workspace_id": "default", "knowledge_id": str(knowledge.id)}
        )
        self.auth.permissions[grant.get_resource_permission_key(None)] = grant.bit()

    def get(self, suffix, query=None, code=200):
        path = f"/workspace/default/knowledge/{suffix}"
        request = APIRequestFactory().get(path, query or {})
        force_authenticate(request, user=SimpleNamespace(id=str(uuid4()), type="TEST"), token=self.auth)
        match = resolve(path, urlconf="knowledge.urls")
        response = json.loads(match.func(request, **match.kwargs).content)
        self.assertEqual(response["code"], code, response)
        return response.get("data")

    def test_batch_and_single_tag_reads_require_the_same_grant(self):
        self.grant(P.KNOWLEDGE_READ, self.hidden)
        self.grant(P.KNOWLEDGE_TAG_READ, self.allowed)
        self.grant(P.KNOWLEDGE_TAG_READ, self.other)
        self.grant(P.KNOWLEDGE_TAG_READ, self.shared)
        ids = [uuid4(), self.hidden.pk, self.allowed.pk, self.other.pk, self.shared.pk, self.allowed.pk]
        groups = self.get("tags", {"knowledge_ids[]": ids})
        self.assertEqual([row["value"] for row in groups[0]["values"]], ["Allowed"])
        self.assertEqual(self.get(f"{self.allowed.pk}/tags")[0]["values"][0]["value"], "Allowed")
        self.get(f"{self.hidden.pk}/tags", code=403)
        self.get(f"{self.other.pk}/tags", code=500)
        self.get(f"{self.shared.pk}/tags", code=500)

    def test_workspace_membership_alone_returns_no_local_tags(self):
        self.assertEqual(self.get("tags", {"knowledge_ids[]": [self.allowed.pk]}), [])
        self.assertEqual(self.get("tags"), [])
        self.get("tags", {"knowledge_ids[]": ["invalid"]}, code=400)

    def test_workspace_manager_is_still_limited_by_workspace_scope_and_selection(self):
        self.auth.roles = {"WORKSPACE_MANAGE:w:default"}
        groups = self.get("tags", {"knowledge_ids[]": [self.shared.pk, self.other.pk, self.hidden.pk]})
        self.assertEqual([row["value"] for row in groups[0]["values"]], ["Hidden"])

    def test_document_tag_list_checks_knowledge_scope_and_document_membership(self):
        self.auth.roles = {"WORKSPACE_MANAGE:w:default"}
        doc = Document.objects.create(knowledge=self.allowed, name="Guide", char_length=0)
        for tag in Tag.objects.filter(knowledge__in=[self.allowed, self.hidden]):
            DocumentTag.objects.create(document=doc, tag=tag)
        suffix = f"document/{doc.pk}/tags"
        groups = self.get(f"{self.allowed.pk}/{suffix}")
        self.assertEqual([row["value"] for row in groups[0]["values"]], ["Allowed"])
        self.assertEqual(self.get(f"{self.allowed.pk}/{suffix}", {"name": "absent"}), [])
        self.get(f"{self.hidden.pk}/{suffix}", code=500)
        self.get(f"{self.shared.pk}/{suffix}", code=500)
