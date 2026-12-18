"""Document operations record labels for the persisted resource type."""

import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.urls import resolve
from rest_framework.test import APIRequestFactory, force_authenticate

from common.auth.struct.auth import Auth
from knowledge.models import Document, DocumentResourceType, Knowledge
from knowledge.views.common import get_document_operation_object_batch
from system_manage.models import Log


class DocumentOperationLogTests(TestCase):
    def setUp(self):
        self.workspace_id = f"operation-log-{uuid4()}"
        self.knowledge = Knowledge.objects.create(name="Operation logs", workspace_id=self.workspace_id)

    def create_document(self, resource_type):
        return Document.objects.create(
            knowledge=self.knowledge,
            name=f"{resource_type}.txt",
            char_length=0,
            resource_type=resource_type,
        )

    def submit(self, method, document_id=None, data=None, batch=False):
        suffix = "batch_delete" if batch else document_id
        path = f"/workspace/{self.workspace_id}/knowledge/{self.knowledge.id}/document/{suffix}"
        request = getattr(APIRequestFactory(), method)(path, data or {}, format="json")
        force_authenticate(
            request,
            user=SimpleNamespace(id=str(uuid4()), type="TEST"),
            token=Auth(roles={f"WORKSPACE_MANAGE:w:{self.workspace_id}"}, permissions={}),
        )
        match = resolve(path, urlconf="knowledge.urls")
        response = match.func(request, **match.kwargs)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content)["code"], 200)

    def assert_log(self, *, menu, operate):
        log = Log.objects.get(workspace_id=self.workspace_id)
        self.assertEqual((log.menu, log.operate), (menu, operate))

    def test_batch_log_only_includes_documents_from_the_authorized_knowledge(self):
        document = self.create_document(DocumentResourceType.DOCUMENT)
        other = Knowledge.objects.create(name="Other", workspace_id=self.workspace_id)
        foreign = Document.objects.create(knowledge=other, name="Foreign", char_length=0)
        ids = [document.id, foreign.id]
        log = get_document_operation_object_batch(ids, self.knowledge.id, self.workspace_id)
        self.assertEqual(log["name"], f"[{document.name}]")
        self.assertEqual(get_document_operation_object_batch(ids, self.knowledge.id, "other")["document_list"], [])

    @patch("knowledge.views.document.DocumentSerializers.Operate")
    def test_edit_logs_labels_for_persisted_resource_type(self, operate):
        operate.return_value.edit.return_value = {"id": str(uuid4())}
        for resource_type, menu, operation in (
            (DocumentResourceType.DOCUMENT, "document", "Modify document"),
            (DocumentResourceType.IMAGE, "image", "Modify image"),
        ):
            with self.subTest(resource_type=resource_type):
                Log.objects.all().delete()
                document = self.create_document(resource_type)
                self.submit("put", document.id, {"name": "renamed.txt"})
                self.assert_log(menu=menu, operate=operation)

    @patch("knowledge.views.document.DocumentSerializers.Operate")
    def test_delete_logs_labels_for_persisted_resource_type(self, operate):
        operate.return_value.delete.return_value = True
        for resource_type, menu, operation in (
            (DocumentResourceType.DOCUMENT, "document", "Delete document"),
            (DocumentResourceType.IMAGE, "image", "Delete image"),
        ):
            with self.subTest(resource_type=resource_type):
                Log.objects.all().delete()
                document = self.create_document(resource_type)
                self.submit("delete", document.id)
                self.assert_log(menu=menu, operate=operation)

    @patch("knowledge.views.document.DocumentSerializers.Batch")
    def test_batch_delete_logs_labels_for_selected_resource_type(self, batch):
        batch.return_value.batch_delete.return_value = True
        for resource_type, menu, operation in (
            (DocumentResourceType.DOCUMENT, "document", "Delete documents in batches"),
            (DocumentResourceType.IMAGE, "image", "Delete images in batches"),
        ):
            with self.subTest(resource_type=resource_type):
                Log.objects.all().delete()
                document = self.create_document(resource_type)
                self.submit(
                    "put",
                    data={"id_list": [str(document.id)], "resource_type": resource_type},
                    batch=True,
                )
                self.assert_log(menu=menu, operate=operation)
