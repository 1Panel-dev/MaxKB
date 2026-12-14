from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.test import SimpleTestCase, TestCase
from rest_framework.exceptions import ValidationError

from application.workflow.common import WorkflowType
from application.workflow.nodes.document_split_node.document_split_node import DocumentSplitNode
from application.workflow.nodes.knowledge_write_node.knowledge_write_node import (
    KnowledgeWriteNode,
    KnowledgeWriteParamSerializer,
)
from knowledge.models import Document, Knowledge, KnowledgeType, Problem
from knowledge.serializers.document import (
    DocumentEditInstanceSerializer,
    DocumentInstanceSerializer,
    DocumentSerializers,
)
from knowledge.serializers.image_document import ImagePreviewUpdateRequest
from knowledge.services.document_name import imported_document_name


class DocumentNameTests(SimpleTestCase):
    def test_create_edit_search_and_image_preview_share_the_same_limit(self):
        self.assertEqual(Document._meta.get_field("name").max_length, 256)
        scope = {"knowledge_id": str(uuid4()), "workspace_id": "default"}
        for serializer, params in (
            (DocumentInstanceSerializer, {}),
            (DocumentEditInstanceSerializer, {}),
            (DocumentSerializers.Query, scope),
            (ImagePreviewUpdateRequest, {}),
        ):
            with self.subTest(serializer=serializer.__name__):
                name = "文" * 252 + ".pdf"
                request = serializer(data={**params, "name": name})
                request.is_valid()
                self.assertEqual(request.data["name"], name)
                request = serializer(data={**params, "name": "文" + name})
                if serializer is DocumentEditInstanceSerializer:
                    with self.assertRaises(ValidationError):
                        request.is_valid()
                else:
                    self.assertFalse(request.is_valid())
                self.assertEqual(request.errors["name"][0].code, "max_length")

    def test_long_import_names_are_stable_and_distinct(self):
        prefix = "report" * 50
        first = imported_document_name(prefix + "A.PDF")
        self.assertEqual(len(first), 256)
        self.assertTrue(first.endswith(".PDF"))
        self.assertEqual(first, imported_document_name(prefix + "A.PDF"))
        self.assertNotEqual(first, imported_document_name(prefix + "B.PDF"))
        for name in (prefix, "docs." + prefix):
            self.assertEqual(len(imported_document_name(name)), 256)
        for extension in (".tar.gz", "." + "x" * 80, "." + "x" * 250):
            shortened = imported_document_name(prefix + extension)
            self.assertEqual(len(shortened), 256)
            self.assertTrue(shortened.endswith(extension))

    def test_workflow_keeps_original_spacing_and_only_shortens_name_based_questions(self):
        name = " " + "a" * 251 + ".pdf"
        long_name = "b" + name
        problems = [long_name, "keep this question"]
        request = KnowledgeWriteParamSerializer(
            many=True,
            data=[{"name": name}, {"name": long_name, "paragraphs": [{"content": "text", "problem_list": problems}]}],
        )
        request.is_valid(raise_exception=True)
        first, second = request.data
        self.assertEqual(first["name"], name)
        self.assertEqual(second["paragraphs"][0]["problem_list"], [second["name"], "keep this question"])
        self.assertEqual(problems[0], long_name)

    def test_workflow_rejects_invalid_names_before_shortening(self):
        for name in (None, "", "  ", "a" * 256 + "\x00"):
            with self.subTest(name=name):
                request = KnowledgeWriteParamSerializer(data={"name": name})
                self.assertFalse(request.is_valid())
                self.assertIn("name", request.errors)


class WorkflowDocumentNameTests(TestCase):
    def test_mixed_batch_uses_saved_names_for_questions_and_execution_details(self):
        knowledge = Knowledge.objects.create(name="Workflow", desc="", type=KnowledgeType.WORKFLOW)
        manager = MagicMock(workflow_type=WorkflowType.KNOWLEDGE)
        manager.get_parameters.return_value = {"knowledge_id": str(knowledge.id), "knowledge_action_id": str(uuid4())}
        names = ["short.pdf", "x" * 141 + ".pdf", "文" * 252 + ".pdf", "文" * 253 + ".pdf"]
        manager.get_reference_field.return_value = [{"name": name, "content": "text"} for name in names]
        split = DocumentSplitNode(
            SimpleNamespace(id="split"),
            manager,
            lambda _: {"document_list": ["source", "documents"], "document_name_relate_problem": True},
        )
        split.execute()
        manager.get_reference_field.return_value = manager.write_context.call_args.args[2]
        write = KnowledgeWriteNode(
            SimpleNamespace(id="write"), manager, lambda _: {"document_list": ["split", "paragraph_list"]}
        )
        with patch.object(write, "post_embedding"):
            write.execute()

        stored_names = [item["name"] for item in write.data["write_content"]]
        self.assertEqual(stored_names[:3], names[:3])
        self.assertEqual(len(stored_names[3]), 256)
        self.assertTrue(stored_names[3].endswith(".pdf"))
        self.assertCountEqual(Document.objects.filter(knowledge=knowledge).values_list("name", flat=True), stored_names)
        self.assertCountEqual(
            Problem.objects.filter(knowledge=knowledge).values_list("content", flat=True), stored_names
        )
