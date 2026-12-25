import json
import re
import threading
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, TestCase
from django.utils import translation
from rest_framework.exceptions import ValidationError

from application.serializers.application import hand_node as hand_application_node
from application.workflow.common import CancelledException, WorkflowType
from application.workflow.nodes import get_node_class
from application.workflow.nodes.ai_chat_node.tools import knowledge as module
from application.workflow.nodes.knowledge_tool_node.base_function import BaseKnowledgeFunction
from application.workflow.nodes.knowledge_tool_node.impl import FUNCTIONS, build_function_map, get_function
from application.workflow.nodes.knowledge_tool_node.impl import common as common_module
from application.workflow.nodes.knowledge_tool_node.knowledge_tool_node import (
    KnowledgeToolNode,
    KnowledgeToolNodeSerializer,
)
from knowledge.models import Document, Embedding, File, Knowledge, KnowledgeFolder, Paragraph, SourceType
from knowledge.serializers.knowledge_workflow import hand_node as hand_knowledge_node
from models_provider.models import Model
from system_manage.services.resource_mapping import get_node_handle_callback, get_workflow_resource
from tools.serializers.tool import hand_node as hand_tool_node
from tools.serializers.tool_workflow import hand_node as hand_tool_workflow_node


def custom(value):
    return {"source": "custom", "value": value}


def reference(*path):
    return {"source": "referencing", "value": list(path)}


def create_node(knowledge_ids, function_name, params, upstream=None, **scope):
    context = {}
    manage = MagicMock()
    manage.get_parameters.return_value = {"workspace_id": "default", "debug": True}
    manage.get_reference_field.side_effect = lambda node_id, fields: (upstream or {}).get(fields[0])
    manage.generate_prompt.side_effect = lambda text: text
    manage.write_context.side_effect = lambda node_id, key, value, append: context.update({key: value})
    data = {"knowledge_id_list": knowledge_ids, "function_name": function_name, "params": params, **scope}
    return KnowledgeToolNode(SimpleNamespace(id="node", properties={}), manage, lambda _: data), context


class KnowledgeToolNodeTests(SimpleTestCase):
    def test_incomplete_or_duplicate_functions_are_rejected(self):
        class Incomplete(BaseKnowledgeFunction):
            name = "incomplete"

        with self.assertRaisesRegex(TypeError, "execute.*params"):
            Incomplete()
        with self.assertRaisesMessage(RuntimeError, "Duplicate"):
            build_function_map([get_function("read_context"), get_function("read_context")])

    def test_available_in_every_workflow_type_with_the_four_functions(self):
        for workflow_type in (WorkflowType.APPLICATION, WorkflowType.KNOWLEDGE, WorkflowType.TOOL):
            self.assertIs(get_node_class("knowledge-tool-node", workflow_type), KnowledgeToolNode)
        self.assertEqual(list(FUNCTIONS), ["search_knowledge", "search_keywords", "read_paragraph", "read_context"])
        with self.assertRaisesMessage(ValueError, "Unknown function"):
            get_function("other")

    def test_parameters_match_the_ai_node_tools(self):
        knowledge = SimpleNamespace(id="kb", name="kb", desc="")
        with patch.object(module.KnowledgeRetrieval, "list_knowledge", return_value=[knowledge]):
            tools = module.get_knowledge_tools(["kb"], "default", {}, threading.Event())
        for tool in tools:
            with self.subTest(tool=tool.name):
                params = get_function(tool.name).params
                # 检索的知识库由节点的检索范围决定，不提供 knowledge_ids；语义检索另支持图片，且文本选填
                names = [param.name for param in params if param.name != "image_list"]
                self.assertEqual(names, [i for i in tool.args if i != "knowledge_ids"])
                required = tool.args_schema.model_json_schema()["required"]
                if tool.name == "search_knowledge":
                    required = []
                self.assertEqual([param.name for param in params if param.required], required)

    def test_references_are_converted_and_empty_optionals_use_defaults(self):
        params = {
            "query": reference("start", "question"),
            "limit": reference("start", "limit"),
        }
        upstream = {"question": 42, "limit": "3"}
        node, _ = create_node(["a", "b"], "search_knowledge", params, upstream)
        expected = {"query": "42", "limit": 3}
        self.assertEqual(node._get_function_params(get_function("search_knowledge"), params), expected)
        # 旧数据中多余的参数被忽略
        params = {"query": custom("q"), "knowledge_ids": custom(["a"]), "limit": custom(None)}
        self.assertEqual(node._get_function_params(get_function("search_knowledge"), params), {"query": "q"})
        self.assertEqual(
            node._get_function_params(get_function("search_keywords"), {"keywords": custom("k"), "offset": custom(0)}),
            {"keywords": "k", "offset": 0},
        )

    def test_referenced_scope_accepts_a_list_json_or_single_id(self):
        scope = {"search_scope_type": "referencing", "search_scope_reference": ["start", "ids"]}
        for value, expected in ((["a", "b", "a"], ["a", "b"]), ('["a", "b"]', ["a", "b"]), ("a", ["a"]), (None, [])):
            with self.subTest(value=value):
                node, _ = create_node([], "search_knowledge", {}, {"ids": value}, **scope)
                self.assertEqual(node._get_search_scope(node.get_parameters()), (expected, None))

    def test_image_list_accepts_uploaded_images_or_file_ids(self):
        a, b = str(uuid.uuid4()), str(uuid.uuid4())
        params = {"image_list": reference("start", "image")}
        for value, expected in (
            ([{"file_id": a, "name": "a.png"}, {"file_id": b}, {"file_id": a}], [a, b]),
            ({"file_id": a}, [a]),
            (a, [a]),
            (json.dumps([a, b]), [a, b]),
        ):
            with self.subTest(value=value):
                node, _ = create_node(["kb"], "search_knowledge", params, {"image": value})
                result = node._get_function_params(get_function("search_knowledge"), params)
                self.assertEqual(result, {"image_list": expected})
        for value in ("abc", [{"name": "a.png"}]):
            node, context = create_node(["kb"], "search_knowledge", params, {"image": value})
            with self.subTest(value=value):
                node.execute()
                self.assertIn("error: image_list contains an invalid file_id", context["result"])

    def test_search_without_text_and_images_returns_a_notice(self):
        empty = {"query": reference("start", "question"), "image_list": reference("start", "image")}
        for params in ({}, empty, {"query": custom("  "), "image_list": custom("[]")}):
            with self.subTest(params=params), translation.override("en-US"):
                node, context = create_node(["kb"], "search_knowledge", params, {"question": "", "image": []})
                node.execute()
                self.assertEqual(context, {"result": "query and image_list cannot both be empty"})

    def test_paragraph_id_accepts_a_segment_or_a_segment_list(self):
        params = {"paragraph_id": reference("search", "value")}
        for value in ("p1", {"id": "p1"}, [{"id": "p1"}, {"id": "p2"}], ["p1"]):
            with self.subTest(value=value):
                node, _ = create_node(["kb"], "read_paragraph", params, {"value": value})
                self.assertEqual(
                    node._get_function_params(get_function("read_paragraph"), params), {"paragraph_id": "p1"}
                )
        for value in ([], {"title": "t"}):
            node, context = create_node(["kb"], "read_paragraph", params, {"value": value})
            with self.subTest(value=value):
                node.execute()
                self.assertTrue(context["result"].startswith("error: "))

    def test_missing_or_invalid_parameters_are_returned_to_the_agent(self):
        node, context = create_node(["kb"], "read_paragraph", {"paragraph_id": reference("start", "missing")})
        node.execute()
        self.assertEqual(context, {"result": "error: paragraph_id is required"})
        params = {"paragraph_id": custom("x"), "start_line": custom("abc")}
        node, context = create_node(["kb"], "read_paragraph", params)
        node.execute()
        self.assertEqual(context, {"result": "error: start_line must be an integer"})

    def test_serializer(self):
        data = {
            "knowledge_id_list": ["019d8ac3-e2c6-7ff2-8956-c9c98f0e11f4"],
            "function_name": "search_knowledge",
            "params": {"query": reference("start-node", "question"), "limit": custom(5)},
        }
        KnowledgeToolNodeSerializer(data=data).is_valid(raise_exception=True)
        scope = {"knowledge_id_list": [], "search_scope_type": "referencing"}
        KnowledgeToolNodeSerializer(
            data={**data, **scope, "search_scope_source": "document", "search_scope_reference": ["search", "list"]}
        ).is_valid(raise_exception=True)
        for invalid in (
            scope,
            {"knowledge_id_list": []},
            {"function_name": "other"},
            {"function_name": "search_keywords", "params": {"keywords": reference()}},
            {"function_name": "search_keywords", "params": {}},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                KnowledgeToolNodeSerializer(data={**data, **invalid}).is_valid(raise_exception=True)

    def test_cancelled_node_stops(self):
        node, _ = create_node(["kb"], "search_knowledge", {"query": custom("q")})
        node.cancel()
        with self.assertRaises(CancelledException):
            node.execute()

    def test_knowledge_is_mapped_and_cleared_on_import(self):
        def workflow_node():
            data = {"knowledge_id_list": ["kb"], "knowledge_list": [{"id": "kb"}]}
            return {"type": "knowledge-tool-node", "properties": {"node_data": data}}

        mappings = get_workflow_resource({"nodes": [workflow_node()]}, get_node_handle_callback("APPLICATION", "app"))
        self.assertEqual([(m.target_type, m.target_id) for m in mappings], [("KNOWLEDGE", "kb")])
        for handler in (hand_application_node, hand_tool_node, hand_tool_workflow_node, hand_knowledge_node):
            node = workflow_node()
            handler(node, {})
            self.assertEqual(node["properties"]["node_data"], {"knowledge_id_list": [], "knowledge_list": []})


class KnowledgeToolNodeDatabaseTests(TestCase):
    def setUp(self):
        folder = KnowledgeFolder.objects.create(id="knowledge-tool", name="Knowledge")
        model = Model.objects.create(name="embedding")
        self.knowledge = Knowledge.objects.create(name="kb", desc="d", folder=folder, embedding_model=model)
        document = Document.objects.create(knowledge=self.knowledge, name="kb.md", char_length=1)
        self.paragraphs = [
            Paragraph.objects.create(
                document=document, knowledge=self.knowledge, title=f"t{i}", content=f"line {i}\nsecond", position=i
            )
            for i in range(3)
        ]

    def run_node(self, function_name, params, hits=(), upstream=None, embedding_error=None, **scope):
        vector = MagicMock()
        vector.query.return_value = vector.hit_test.return_value = [
            {
                "paragraph_id": p.id,
                "source_id": p.id,
                "source_type": SourceType.PARAGRAPH.value,
                "similarity": 0.7,
                "comprehensive_score": 0.7,
            }
            for p in hits
        ]
        embedding = MagicMock()
        embedding.embed_query.side_effect = embedding_error
        node, context = create_node([str(self.knowledge.id)], function_name, params, upstream, **scope)
        with (
            patch.object(module.VectorStore, "get_embedding_vector", return_value=vector),
            patch.object(module, "get_model_instance_by_model_workspace_id", return_value=embedding),
        ):
            node.execute()
        self.vector = vector
        json.dumps(context)
        return context

    def ids(self, context):
        """按返回顺序取结果文本中的分段 ID。"""
        return re.findall(r"^\[(?:before: |after: )?([0-9a-f-]{36})\]", context["result"], re.M)

    def test_ids_in_search_result_can_be_read(self):
        first, middle, last = self.paragraphs
        for function_name, name in (("search_knowledge", "query"), ("search_keywords", "keywords")):
            context = self.run_node(function_name, {name: custom("line")}, [middle])
            self.assertEqual(self.ids(context), [str(middle.id)])
            self.assertIn("line 1", context["result"])
            self.assertIn("status: new_results", context["result"])
            self.assertNotIn("left", context["result"])

        upstream = {"id": self.ids(context)[0]}
        params = {"paragraph_id": reference("agent", "id")}
        context = self.run_node("read_paragraph", {**params, "start_line": custom(2)}, upstream=upstream)
        self.assertIn("2- second", context["result"])
        self.assertNotIn("line 1\n", context["result"])
        self.assertEqual(self.ids(context), [str(middle.id)])
        self.assertIn("kb.md", context["result"])

        context = self.run_node("read_context", params, upstream=upstream)
        self.assertEqual(self.ids(context), [str(first.id), str(last.id)])

    def test_details_keep_a_short_copy_of_the_full_result(self):
        paragraph = self.paragraphs[0]
        paragraph.content = "long text " * 1000
        paragraph.save()
        params = {"paragraph_id": custom(str(paragraph.id))}
        node, context = create_node([str(self.knowledge.id)], "read_paragraph", params)
        node.workflow_manage.get_context.side_effect = lambda node_id, key: context.get(key)
        node.execute()
        details = node.get_details()
        self.assertGreater(len(context["result"]), 5000)
        self.assertLess(len(details["result"]), 600)
        self.assertIn("省略", details["result"])
        self.assertEqual(details["params"], {"paragraph_id": str(paragraph.id)})
        self.assertNotIn("paragraph_list", details)

    def test_agent_is_told_how_to_continue(self):
        context = self.run_node("search_knowledge", {"query": custom("q")})
        self.assertRegex(context["result"], "^status: no_results\nnext: ")
        params = {"keywords": custom("line"), "limit": custom(1)}
        context = self.run_node("search_keywords", params, self.paragraphs[:2])
        self.assertIn("next_offset=1", context["result"])
        with self.assertLogs("max_kb", "ERROR"):
            params = {"query": custom("q")}
            context = self.run_node("search_knowledge", params, embedding_error=ConnectionError("down"))
        self.assertIn("status: semantic_search_unavailable", context["result"])
        self.assertIn("search_keywords", context["result"])

    def test_correctable_errors_are_returned_but_system_failures_fail(self):
        paragraph_id = custom(str(self.paragraphs[0].id))
        for params, message in (
            ({"paragraph_id": custom(str(self.knowledge.id))}, "error: Passage not found"),
            ({"paragraph_id": paragraph_id, "start_line": custom(99)}, "error: start_line is out of range"),
        ):
            with self.subTest(message=message):
                self.assertTrue(self.run_node("read_paragraph", params)["result"].startswith(message))
        with (
            patch.object(module.KnowledgeRetrieval, "list_knowledge", side_effect=ConnectionError("db down")),
            self.assertLogs("max_kb", "ERROR"),
            self.assertRaisesMessage(ValueError, "Knowledge retrieval failed: db down"),
        ):
            self.run_node("read_paragraph", {"paragraph_id": paragraph_id})

    def search_images(self, params, supported=True, **scope):
        """使用真实的向量检索，只替换向量模型。"""
        embedding = MagicMock()
        embedding.supports_image_embedding.return_value = supported
        embedding.embed_query.return_value = [1.0, 0.0]
        embedding.embed_images.side_effect = lambda images: [[0.0, 1.0] for _ in images]
        self.embedding = embedding
        node, context = create_node([str(self.knowledge.id)], "search_knowledge", params, **scope)
        with patch.object(common_module, "get_model_instance_by_model_workspace_id", return_value=embedding):
            node.execute()
        json.dumps(context)
        return context

    def create_file(self, name, **meta):
        file = File(file_name=name, meta=meta)
        file.save(b"content")
        return str(file.id)

    def test_search_by_images(self):
        text_hit, image_hit, _ = self.paragraphs
        for paragraph, vector in ((text_hit, [1.0, 0.0]), (image_hit, [0.0, 1.0])):
            Embedding.objects.create(
                id=str(uuid.uuid4()),
                source_id=str(paragraph.id),
                source_type=SourceType.PARAGRAPH,
                knowledge=self.knowledge,
                document_id=paragraph.document_id,
                paragraph=paragraph,
                embedding=vector,
                search_vector="",
                meta={},
            )
        image = custom(self.create_file("a.png"))
        context = self.search_images({"image_list": image})
        self.assertEqual(self.ids(context), [str(image_hit.id)])
        self.assertIn("line 1", context["result"])
        self.embedding.embed_query.assert_not_called()
        self.assertTrue(self.embedding.embed_images.call_args.args[0][0].startswith("data:image/png;base64,"))
        context = self.search_images({"query": custom("line"), "image_list": image})
        self.assertCountEqual(self.ids(context), [str(text_hit.id), str(image_hit.id)])
        context = self.search_images({"query": custom("q"), "image_list": image, "limit": custom(1)})
        self.assertEqual(len(self.ids(context)), 1)

        other = Document.objects.create(knowledge=self.knowledge, name="other.md", char_length=1)
        scope = {"search_scope_type": "referencing", "search_scope_source": "document"}
        scope.update(search_scope_reference=["s", "ids"], upstream={"ids": [str(other.id)]})
        self.assertIn("status: no_results", self.search_images({"image_list": image}, **scope)["result"])

    def test_unusable_images_are_reported_to_the_agent(self):
        image = self.create_file("a.png")
        context = self.search_images({"image_list": custom(image)}, supported=False)
        self.assertRegex(context["result"], "^error: .+: kb$")
        for file_id in (str(uuid.uuid4()), self.create_file("a.txt")):
            with self.subTest(file_id=file_id):
                context = self.search_images({"image_list": custom(file_id)})
                self.assertTrue(context["result"].startswith("error: "))
        too_many = json.dumps([str(uuid.uuid4()) for _ in range(11)])
        self.assertRegex(self.search_images({"image_list": custom(too_many)})["result"], "^error: .*10")

    def test_scope_can_reference_knowledge_or_documents(self):
        other = Document.objects.create(knowledge=self.knowledge, name="other.md", char_length=1)
        hidden = Paragraph.objects.create(document=other, knowledge=self.knowledge, title="", content="hidden")
        item = self.paragraphs[0]
        document_id = str(item.document_id)
        scope = {"search_scope_type": "referencing", "search_scope_reference": ["search", "scope"]}

        # 引用知识库：不使用自定义选择的知识库
        upstream = {"scope": [str(self.knowledge.id)]}
        context = self.run_node("search_knowledge", {"query": custom("q")}, [item], upstream, **scope)
        self.assertEqual(self.ids(context), [str(item.id)])
        self.assertIsNone(self.vector.query.call_args.args[3])

        # 引用文档：检索和读取都限定在文档内
        scope["search_scope_source"] = "document"
        upstream = {"scope": [document_id]}
        context = self.run_node("search_knowledge", {"query": custom("q")}, [item, hidden], upstream, **scope)
        self.assertEqual(self.vector.query.call_args.args[3], [document_id])
        self.assertEqual(self.ids(context), [str(item.id)])
        self.run_node("search_keywords", {"keywords": custom("q")}, [item], upstream, **scope)
        self.assertEqual(self.vector.hit_test.call_args.kwargs["document_id_list"], [document_id])
        context = self.run_node("read_paragraph", {"paragraph_id": custom(str(item.id))}, (), upstream, **scope)
        self.assertEqual(self.ids(context), [str(item.id)])
        context = self.run_node("read_paragraph", {"paragraph_id": custom(str(hidden.id))}, (), upstream, **scope)
        self.assertIn("error: Passage not found", context["result"])

        # 上游范围为空时不检索
        for source in ("knowledge", "document"):
            scope["search_scope_source"] = source
            context = self.run_node("search_knowledge", {"query": custom("q")}, [item], {"scope": []}, **scope)
            self.assertIn("status: no_results", context["result"])
            self.vector.query.assert_not_called()
