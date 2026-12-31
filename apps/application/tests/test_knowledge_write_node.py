from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from django.test import SimpleTestCase, TestCase

from application.workflow.common import WorkflowType
from application.workflow.nodes.document_split_node.document_split_node import DocumentSplitNode
from application.workflow.nodes.knowledge_write_node.knowledge_write_node import (
    KnowledgeWriteNode,
    KnowledgeWriteParamSerializer,
    get_document_paragraph_model,
)
from knowledge.models import Knowledge, KnowledgeType, Paragraph, Problem
from knowledge.services.document_strategy import document_source_hash
from knowledge.services.incremental_sync import paragraph_hash


class KnowledgeWriteNodeTests(SimpleTestCase):
    def build_document(self, **paragraph):
        request = KnowledgeWriteParamSerializer(data=[{"name": "example.md", "paragraphs": [paragraph]}], many=True)
        self.assertTrue(request.is_valid(), request.errors)
        return get_document_paragraph_model("knowledge-id", request.data[0])

    def test_strips_nuls_from_paragraph_fields_before_validation_and_sync_hashing(self):
        models = self.build_document(
            title="标\x00题",
            content="正\x00文\x00内容",
            chunks=["正\x00文", "内容"],
            problem_list=["问\x00题", "普通问题"],
        )
        document = models["document"]
        paragraph = models["paragraph_model_list"][0]
        snapshot = {"title": "标题", "content": "正文内容"}
        self.assertEqual(paragraph.title, "标题")
        self.assertEqual(paragraph.content, "正文内容")
        self.assertEqual(paragraph.chunks, ["正文", "内容"])
        questions = [item.problem_content for item in models["problem_paragraph_object_list"]]
        self.assertEqual(questions, ["问题", "普通问题"])
        self.assertEqual(paragraph.source_snapshot, snapshot)
        self.assertEqual(paragraph.source_hash, paragraph_hash("标题", "正文内容"))
        self.assertEqual(document.source_hash, document_source_hash([snapshot]))
        self.assertEqual(document.char_length, len("正文内容"))

    def test_preserves_literal_unicode_escape_in_text_and_supplied_chunks(self):
        text = r"a\u0000b"
        models = self.build_document(content=text, chunks=[text])
        paragraph = models["paragraph_model_list"][0]
        self.assertEqual(paragraph.content, text)
        self.assertEqual(paragraph.chunks, [text])
        self.assertEqual(models["document"].char_length, len(text))

    def test_generates_chunks_from_cleaned_text_without_removing_literal_escape(self):
        models = self.build_document(content="a\x00b" + r"\u0000c")
        paragraph = models["paragraph_model_list"][0]
        self.assertEqual(paragraph.content, r"ab\u0000c")
        self.assertEqual("".join(paragraph.chunks), paragraph.content)

    def test_nul_only_content_follows_blank_content_rules(self):
        models = self.build_document(content="\x00")
        paragraph = models["paragraph_model_list"][0]
        self.assertEqual(paragraph.content, "")
        self.assertEqual(paragraph.chunks, [])

    def test_chunks_cannot_be_blank_after_stripping_nuls(self):
        request = KnowledgeWriteParamSerializer(
            data={"name": "example.md", "paragraphs": [{"content": "正文", "chunks": ["\x00"]}]}
        )
        self.assertFalse(request.is_valid())
        self.assertEqual(request.errors["paragraphs"][0]["chunks"][0][0].code, "blank")


class KnowledgeWritePersistenceTests(TestCase):
    def test_qa_split_and_write_preserve_literal_escape_but_remove_nuls(self):
        knowledge = Knowledge.objects.create(name="QA", desc="", type=KnowledgeType.WORKFLOW)
        manager = MagicMock(workflow_type=WorkflowType.KNOWLEDGE)
        manager.get_parameters.return_value = {"knowledge_id": str(knowledge.id), "knowledge_action_id": str(uuid4())}
        table = "| Title | Content | Question |\n| --- | --- | --- |\n| Test | a\x00b\\u0000c | Wh\x00at? |\n"
        manager.get_reference_field.return_value = [{"name": "qa.md", "content": table}]
        split = DocumentSplitNode(
            SimpleNamespace(id="split"),
            manager,
            lambda _: {"document_list": ["source", "documents"], "split_strategy": "qa"},
        )
        context = {}
        split.write_context = context.__setitem__
        split.execute()
        writer = KnowledgeWriteNode(SimpleNamespace(id="write"), manager, lambda _: {})
        documents, _, _ = writer.save(context["paragraph_list"], None)

        paragraph = Paragraph.objects.get(document=documents[0])
        self.assertEqual(paragraph.content, r"ab\u0000c")
        self.assertEqual("".join(paragraph.chunks), paragraph.content)
        self.assertEqual(paragraph.source_snapshot["content"], paragraph.content)
        self.assertEqual(Problem.objects.get(knowledge=knowledge).content, "What?")
