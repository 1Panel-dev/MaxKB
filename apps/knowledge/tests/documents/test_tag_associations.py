"""Tag counts and the linked/unlinked lists must describe the same resources."""

import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.urls import resolve
from rest_framework.test import APIRequestFactory, force_authenticate

from common.auth.struct.auth import Auth
from knowledge.models import Document, DocumentResourceType, DocumentTag, Knowledge, KnowledgeType, Tag


class TagAssociationTests(TestCase):
    def setUp(self):
        self.knowledge = Knowledge.objects.create(name="Library")
        self.tag = Tag.objects.create(knowledge=self.knowledge, key="Product", value="MK")
        self.document = Document.objects.create(knowledge=self.knowledge, name="Guide", char_length=0)
        self.image = self.create_image("Cover")
        self.enterContext(patch("common.log.log.Log.save"))

    def create_image(self, name, **kwargs):
        return Document.objects.create(
            knowledge=self.knowledge, name=name, char_length=0, resource_type=DocumentResourceType.IMAGE, **kwargs
        )

    def request(self, method, suffix, data=None, *, expected_code=200):
        workspace_id = self.knowledge.workspace_id
        path = f"/workspace/{workspace_id}/knowledge/{self.knowledge.id}/{suffix}"
        request = getattr(APIRequestFactory(), method)(path, data, format="json")
        force_authenticate(
            request,
            user=SimpleNamespace(id=str(uuid4()), type="TEST"),
            token=Auth(roles={f"WORKSPACE_MANAGE:w:{workspace_id}"}, permissions={}),
        )
        match = resolve(path, urlconf="knowledge.urls")
        response = match.func(request, **match.kwargs)
        result = json.loads(response.content)
        self.assertEqual(result["code"], expected_code, result)
        return result.get("data")

    def test_counts_are_per_value_and_exclude_missing_or_moved_resources(self):
        Tag.objects.create(knowledge=self.knowledge, key=self.tag.key, value="Unused")
        disabled = self.create_image("Diagram", is_active=False)
        moved = self.create_image("Moved")
        for document in (self.document, self.image, disabled, moved):
            DocumentTag.objects.create(document=document, tag=self.tag)
        moved.knowledge = Knowledge.objects.create(name="Other")
        moved.save(update_fields=["knowledge"])
        DocumentTag.objects.create(document_id=uuid4(), tag=self.tag)

        groups = self.request("get", "tags")
        self.assertEqual([group["key"] for group in groups], ["Product"])
        counts = {row["value"]: (row["doc_count"], row["image_count"]) for row in groups[0]["values"]}
        self.assertEqual(counts, {"MK": (1, 2), "Unused": (0, 0)})
        filtered = self.request("get", "tags", {"name": "mk"})
        self.assertEqual(filtered[0]["values"], [row for row in groups[0]["values"] if row["value"] == "MK"])

    def test_foreign_tag_rejects_the_whole_image_association(self):
        other = Knowledge.objects.create(name="Other")
        foreign_tag = Tag.objects.create(knowledge=other, key=self.tag.key, value=self.tag.value)
        self.request(
            "post",
            "document/batch_add_tag",
            {"document_ids": [str(self.image.id)], "tag_ids": [str(self.tag.id), str(foreign_tag.id)]},
            expected_code=500,
        )
        self.assertFalse(DocumentTag.objects.filter(document=self.image).exists())

    def test_single_document_tag_batches_reject_foreign_tags_before_any_change(self):
        other = Knowledge.objects.create(name="Other")
        foreign = Tag.objects.create(knowledge=other, key="Product", value="Other")
        ids = [str(self.tag.id), str(foreign.id)]
        path = f"document/{self.document.id}/tags"
        self.request("post", path, ids, expected_code=500)
        self.assertFalse(DocumentTag.objects.filter(document=self.document).exists())
        relation = DocumentTag.objects.create(document=self.document, tag=self.tag)
        self.request("put", f"{path}/batch_delete", ids, expected_code=500)
        self.assertTrue(DocumentTag.objects.filter(pk=relation.pk).exists())

    def test_tag_deletion_only_unlinks_values_from_the_selected_knowledge(self):
        other = Knowledge.objects.create(name="Other")
        foreign = Tag.objects.create(knowledge=other, key=self.tag.key, value=self.tag.value)
        foreign_doc = Document.objects.create(knowledge=other, name="Other", char_length=0)
        sibling = Tag.objects.create(knowledge=self.knowledge, key=self.tag.key, value="Sibling")
        for document, tag in ((self.document, self.tag), (self.image, sibling), (foreign_doc, foreign)):
            DocumentTag.objects.create(document=document, tag=tag)
        self.request("put", "tags/batch_delete", [str(self.tag.id), str(foreign.id)], expected_code=500)
        self.request("delete", f"tags/{foreign.id}/value", expected_code=500)
        self.assertEqual(DocumentTag.objects.count(), 3)
        self.request("put", "tags/batch_delete", [str(self.tag.id)])
        self.assertEqual(list(Tag.objects.values_list("id", flat=True)), [foreign.id])
        self.assertEqual(DocumentTag.objects.get().tag_id, foreign.id)

    def test_workflow_image_links_change_only_the_image_count_and_image_list(self):
        self.knowledge.type = KnowledgeType.WORKFLOW
        self.knowledge.save(update_fields=["type"])
        DocumentTag.objects.create(document=self.document, tag=self.tag)
        other = self.create_image("Diagram")
        image_ids = [str(self.image.id), str(other.id)]
        tag_ids = [str(self.tag.id)]
        self.request("post", "document/batch_add_tag", {"document_ids": image_ids, "tag_ids": tag_ids})
        row = self.request("get", "tags")[0]["values"][0]
        self.assertEqual((row["doc_count"], row["image_count"]), (1, 2))

        self.request("put", f"tag/{self.tag.id}/docs_delete", {"id_list": [str(self.image.id)]})
        row = self.request("get", "tags")[0]["values"][0]
        self.assertEqual((row["doc_count"], row["image_count"]), (1, 1))
        query = {"tags[]": tag_ids, "resource_type": "image"}
        linked = self.request("get", "document/1/20", query)
        unlinked = self.request("get", "document/1/20", {**query, "tag_exclude": "true"})
        self.assertEqual([item["id"] for item in linked["records"]], [str(other.id)])
        self.assertEqual([item["id"] for item in unlinked["records"]], [str(self.image.id)])
