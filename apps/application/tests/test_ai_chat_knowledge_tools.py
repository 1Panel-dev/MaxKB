import re
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.contrib.postgres.search import SearchVector
from django.db.models import Value
from django.test import SimpleTestCase, TestCase
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from application.serializers.application import hand_node as hand_application_node
from application.workflow.common import (
    AsyncRunner,
    CancelledException,
    Node,
    Workflow,
    WorkflowType,
    get_node_parameters,
)
from application.workflow.nodes.ai_chat_node.agent import create_agent
from application.workflow.nodes.ai_chat_node.ai_chat_node import AgentCallBack, AIChatNode
from application.workflow.nodes.ai_chat_node.tools import knowledge as module
from application.workflow.workflow_manage import WorkflowManage
from knowledge.models import Document, Embedding, Knowledge, KnowledgeFolder, Paragraph, SearchMode, SourceType
from knowledge.serializers.knowledge_workflow import hand_node as hand_knowledge_node
from knowledge.vector.pg_vector import PGVector
from models_provider.models import Model
from system_manage.services.resource_mapping import get_node_handle_callback, get_workflow_resource
from tools.serializers.tool import hand_node as hand_tool_node
from tools.serializers.tool_workflow import hand_node as hand_tool_workflow_node


def paragraph(paragraph_id, content="content"):
    return {"id": paragraph_id, "content": content, "document_name": "doc", "knowledge_name": "kb"}


def status_of(text):
    return re.match(r"status: (\w+)", text).group(1)


def remaining_of(text):
    return int(re.search(r"(\d+) search(es)? left", text).group(1))


def ids_of(text):
    return re.findall(r"^\[(?:before: |after: )?([0-9a-f-]{36}|\d+)\]", text, re.MULTILINE)


class KnowledgeRetrievalLoopTests(SimpleTestCase):
    def setUp(self):
        self.retrieval = module.KnowledgeRetrieval(["kb"], "default", {}, threading.Event())

    def search(self, query, results=(), tool="search_knowledge", has_more=False, **kwargs):
        with patch.object(self.retrieval, "_retrieve", return_value=(list(results), has_more, [])) as retrieve:
            return getattr(self.retrieval, tool)(query, **kwargs), retrieve

    def test_feedback_converges_and_repeated_passages_are_not_resent(self):
        first, _ = self.search("a", [paragraph("1")])
        self.assertEqual(status_of(first), "new_results")
        self.assertIn("[1] doc (kb), 1 line\n1- content", first)
        second, _ = self.search("b", [paragraph("1")])
        self.assertEqual(status_of(second), "no_new_results")
        self.assertNotIn("1- content", second)
        self.assertIn("already shown", second)
        self.assertEqual(status_of(self.search("c")[0]), "no_results")

    def test_duplicate_query_does_not_search_again_but_other_tool_does(self):
        self.search("Refund  policy")
        result, retrieve = self.search("refund policy")
        self.assertEqual(status_of(result), "duplicate_query")
        self.assertEqual(remaining_of(result), module.MAX_SEARCH_COUNT - 1)
        retrieve.assert_not_called()
        self.assertEqual(status_of(self.search("refund policy", tool="search_keywords")[0]), "no_results")

    def test_search_limit_terminates_the_loop(self):
        for index in range(module.MAX_SEARCH_COUNT):
            self.search(f"query {index}")
        result, retrieve = self.search("one more")
        self.assertEqual((status_of(result), remaining_of(result)), ("search_limit_reached", 0))
        retrieve.assert_not_called()

    def test_failure_is_reported_retryable_and_counted(self):
        with patch.object(self.retrieval, "_retrieve", side_effect=RuntimeError("embedding down")):
            with self.assertLogs("max_kb", "ERROR"), self.assertRaisesMessage(module.ToolException, "embedding down"):
                self.retrieval.search_knowledge("a")
        result, retrieve = self.search("a")
        retrieve.assert_called_once()
        self.assertEqual(remaining_of(result), module.MAX_SEARCH_COUNT - 2)

    def test_scope_outside_linked_knowledge_and_cancellation(self):
        with self.assertRaisesMessage(module.ToolException, "Unknown knowledge_ids"):
            self.retrieval.search_knowledge("a", knowledge_ids=["other"])
        self.retrieval.cancel_event.set()
        with self.assertRaises(CancelledException):
            self.retrieval.search_knowledge("a")

    def test_keyword_pages_continue_until_the_depth_limit(self):
        page, _ = self.search("E1", [paragraph("1", "E1")], tool="search_keywords", has_more=True)
        self.assertIn("passage 1, more available (next_offset=5)", page)
        self.assertIn("offset=5", page.rsplit("next: ", 1)[1])
        page, retrieve = self.search("E1", [paragraph("2")], tool="search_keywords", has_more=True, limit=99, offset=95)
        self.assertEqual(retrieve.call_args.args[3:], (5, 95))
        self.assertIn("status: new_results | passage 96, no more pages", page)
        with self.assertRaisesMessage(module.ToolException, "offset must be less than"):
            self.retrieval.search_keywords("E1", offset=module.MAX_KEYWORD_DEPTH)
        self.assertNotIn("pages", self.search("question", [paragraph("3")])[0])

    def test_content_budget_leaves_only_positions(self):
        with patch.object(module, "MAX_CONTENT_COUNT", 1):
            result, _ = self.search("content", [paragraph("1"), paragraph("2")], tool="search_keywords")
        self.assertEqual(status_of(result), "new_results")
        self.assertEqual(result.count("1: content"), 1)
        self.assertIn("[2] doc (kb), 1 line\n[content omitted", result)
        self.assertIn("[not shown: matching lines 1]", result)

    def test_keyword_results_list_every_match_like_grep(self):
        lines = [f"filler {i} " + "x" * 50 for i in range(1, 101)]
        lines[45], lines[70] = "E1024 only", "code E1024 timeout"
        result, _ = self.search("E1024", [paragraph("1", "\n".join(lines))], tool="search_keywords")
        body = result.split("\n\n")[1].split("\n")
        self.assertEqual(
            [re.match(r"\d+[:-]|--|\[", line).group() for line in body],
            ["[", "45-", "46:", "47-", "--", "70-", "71:", "72-"],
        )
        self.assertNotIn("next:", result)

    def test_table_matches_include_header_and_unread_lines_are_reported_until_read(self):
        header = ["| room | state | note |", "| --- | --- | --- |"]
        rows = [f"| {i} | {'rented' if i % 2 else 'vacant'} | {'n' * 80} |" for i in range(3, 151)]
        item = paragraph("1", "\n".join(header + rows))
        with patch.object(module, "MAX_PASSAGE_LENGTH", module.MIN_PASSAGE_LENGTH):
            result, _ = self.search("rented", [item], tool="search_keywords")
        body = result.split("\n\n")[1].split("\n")
        self.assertEqual(body[1:4], ["1- " + header[0], "2- " + header[1], "3: " + rows[0]])
        self.assertEqual(body[4:6], ["--", "5: " + rows[2]])
        self.assertIn("[not shown: matching lines ", body[-1])
        self.assertIn("read_paragraph before listing", result)

        # 再次命中同一分段时，继续给出还没展示过的命中行
        result, _ = self.search("rented vacant", [item], tool="search_keywords")
        self.assertEqual(status_of(result), "new_results")
        self.assertNotIn("\n3: ", result)
        self.retrieval._mark_shown("1", "doc", range(150))
        result, _ = self.search("rented  n", [item], tool="search_keywords")
        self.assertEqual(status_of(result), "no_new_results")
        self.assertIn("[all matching lines were already shown]", result)

    def test_semantic_results_are_excerpts_without_match_marks(self):
        content = "\n".join(f"filler {i} " + "x" * 90 for i in range(1, 201)).replace("filler 150 ", "refund 150 ")
        result, _ = self.search("refund", [paragraph("1", content)])
        self.assertIn("\n148- filler 148", result)
        self.assertIn("\n150- refund 150", result)
        self.assertRegex(result, r"\[excerpt: lines 148-\d+ of 200\]")
        self.assertIn("next: Some passages are excerpts", result)
        self.assertIn("\n1- filler 1 ", self.search("unrelated wording", [paragraph("2", content)])[0])

    def test_keywords_prefer_exact_terms_over_their_segments(self):
        passage = module.Passage("产品化项目\n产品\n项目说明\n无关")
        self.assertEqual(list(passage.match_keywords("产品化项目")), [0])
        # 排除词不标记为命中，只有排除词时按普通词处理
        self.assertEqual(list(passage.match_keywords("说明 -产品")), [2])
        self.assertEqual(list(passage.match_keywords("-无关")), [3])
        # 没有原样出现时退回分词
        self.assertEqual(list(module.Passage("产品说明\n无关").match_keywords("产品化项目")), [0])

    def test_image_hit_is_returned_apart_from_numbered_content(self):
        hit = {**paragraph("1", "text"), "hit_asset": {"file_id": "f", "ocr_text": "ocr\nnext: x"}}
        result = self.search("a", [hit])[0]
        self.assertIn("1- text\n[matched image: ![](./oss/file/f)]\n[image text: ocr next: x]", result)

    def test_long_lines_are_wrapped_without_losing_text_or_splitting_images(self):
        image = "![说明，文字](./oss/file/" + "a" * 60 + ")"
        for content in ("一句话。" * 200, "x" * 950, "字" * 180 + image + "尾" * 300):
            lines = module.Passage(content).lines
            self.assertEqual("".join(lines), content)
            self.assertLessEqual(max(map(len, lines)), module.MAX_LINE_LENGTH + len(image))
            if image in content:
                self.assertTrue(any(image in line for line in lines))
        self.assertEqual(module.Passage("a\n\nb").lines, ["a", "", "b"])
        self.assertEqual(module.Passage("").lines, [])

    def test_wrapped_table_row_is_shown_whole(self):
        row = "| " + "长" * 150 + " | " + "文" * 150 + " key |"
        passage = module.Passage("| a | b |\n| --- | --- |\n| other | x |\n" + row)
        selected, matched = passage.select_matches(passage.match_keywords("key"), 2000)
        self.assertEqual("".join(passage.lines[i] for i in sorted(selected) if i > 2), row)
        self.assertTrue({0, 1} <= selected)
        self.assertNotIn(2, selected)
        self.assertEqual(len(matched), 1)

    def test_agent_refines_the_query_from_feedback_until_it_can_answer(self):
        class FakeModel(FakeMessagesListChatModel):
            def bind_tools(self, tools, **_kwargs):
                return self

        def call(call_id, query):
            args = {"query": query}
            return AIMessage(content="", tool_calls=[{"id": call_id, "name": "search_knowledge", "args": args}])

        model = FakeModel(responses=[call("1", "vague"), call("2", "refined"), AIMessage(content="42 days")])
        messages, errors = [], []
        knowledge = SimpleNamespace(id="kb", name="Policy", desc="")
        with (
            patch.object(module.KnowledgeRetrieval, "list_knowledge", return_value=[knowledge]),
            patch.object(
                module.KnowledgeRetrieval,
                "_retrieve",
                side_effect=[([], False, []), ([paragraph("1", "42 days")], False, [])],
            ),
        ):
            runner = AsyncRunner()
            tools = module.get_knowledge_tools(["kb"], "default", {}, runner.cancel_event)
            create_agent(
                model,
                SystemMessage(module.KNOWLEDGE_SYSTEM_PROMPT),
                [HumanMessage("How long?")],
                "{}",
                AgentCallBack(messages.append, errors.append),
                str(uuid4()),
                None,
                tools,
                async_runner=runner,
            )
        self.assertEqual(errors, [None])
        results = [m.content for m in messages if isinstance(m, ToolMessage)]
        self.assertEqual([status_of(r) for r in results], ["no_results", "new_results"])
        self.assertIn("42", "".join(m.text for m in messages if isinstance(m, AIMessage)))


class KnowledgeToolDatabaseTests(TestCase):
    def setUp(self):
        folder = KnowledgeFolder.objects.create(id="skill-knowledge", name="Knowledge")
        self.models = [Model.objects.create(name=f"embedding {i}") for i in range(2)]
        self.knowledge = [
            Knowledge.objects.create(name=f"kb {i}", desc="d", folder=folder, embedding_model=model)
            for i, model in enumerate(self.models)
        ]
        self.paragraphs = [self._paragraphs(knowledge) for knowledge in self.knowledge]
        self.broken, self.model_calls = set(), []

    def get_model(self, model_id, _workspace_id):
        """向量即模型 ID，用于核对每组使用的模型；broken 中的模型调用失败。"""
        self.model_calls.append(model_id)

        def embed_query(_):
            if model_id in self.broken:
                raise ConnectionError("model down")
            return [model_id]

        return SimpleNamespace(embed_query=embed_query)

    @staticmethod
    def _paragraphs(knowledge):
        document = Document.objects.create(knowledge=knowledge, name=f"{knowledge.name}.md", char_length=1)
        return [
            Paragraph.objects.create(
                document=document, knowledge=knowledge, title=f"t{i}", content=f"{knowledge.name} p{i}", position=i
            )
            for i in range(3)
        ]

    def tools(self, knowledge, **params):
        tools = module.get_knowledge_tools([k.id for k in knowledge], "default", params, threading.Event())
        return {tool.name: tool for tool in tools}

    def search(self, tool, hits, argument="query", **args):
        """hits：向量库对每个知识库分组返回的分段。"""
        vector = MagicMock()
        vector.hit_test.side_effect = vector.query.side_effect = [
            [
                {
                    "paragraph_id": p.id,
                    "source_id": p.id,
                    "source_type": SourceType.PARAGRAPH.value,
                    "similarity": 0.7,
                    "comprehensive_score": 0.7,
                }
                for p in group
            ]
            for group in hits
        ]
        with (
            patch.object(module.VectorStore, "get_embedding_vector", return_value=vector),
            patch.object(module, "get_model_instance_by_model_workspace_id", side_effect=self.get_model),
        ):
            return tool.invoke({argument: "q", **args}), vector

    def test_different_embedding_models_are_searched_separately_and_interleaved(self):
        result, vector = self.search(self.tools(self.knowledge)["search_knowledge"], self.paragraphs)
        self.assertEqual(
            re.findall(r"\] (.+), 1 line", result),
            [f"kb {k}.md (kb {k}), title: t{i}" for i, k in ((0, 0), (0, 1), (1, 0), (1, 1), (2, 0))],
        )
        self.assertEqual([c.args[1] for c in vector.query.call_args_list], [[m.id] for m in self.models])
        self.paragraphs[0][0].refresh_from_db()
        self.assertEqual(self.paragraphs[0][0].hit_num, 1)

    def test_keywords_search_needs_no_model_and_debug_skips_statistics(self):
        tool = self.tools(self.knowledge, debug=True)["search_keywords"]
        result, vector = self.search(tool, [self.paragraphs[0][:1]], argument="keywords")
        self.assertEqual(ids_of(result), [str(self.paragraphs[0][0].id)])
        self.assertEqual(vector.hit_test.call_args.args[5:], (SearchMode.keywords, None))
        self.paragraphs[0][0].refresh_from_db()
        self.assertEqual(self.paragraphs[0][0].hit_num, 0)

    def test_broken_model_keeps_other_knowledge_and_is_not_retried(self):
        self.broken = {self.models[0].id}
        tools = self.tools(self.knowledge)
        with self.assertLogs("max_kb", "ERROR"):
            result, _ = self.search(tools["search_knowledge"], [self.paragraphs[1][:1]])
        self.assertEqual(status_of(result), "new_results")
        self.assertEqual(ids_of(result), [str(self.paragraphs[1][0].id)])
        self.assertIn(f"[semantic search unavailable for: kb 0 ({self.knowledge[0].id}); use search_keywords", result)

        self.search(tools["search_knowledge"], [[]], limit=6)
        self.assertEqual(self.model_calls.count(self.models[0].id), 1)
        # 全文检索不受影响
        result, _ = self.search(tools["search_keywords"], [self.paragraphs[0][:1]], argument="keywords")
        self.assertEqual(status_of(result), "new_results")

    def test_missing_model_reports_semantic_search_unavailable(self):
        knowledge = self.knowledge[0]
        # 模型记录已删除，与未配置模型一致
        knowledge.embedding_model = None
        knowledge.save()
        result, vector = self.search(self.tools([knowledge])["search_knowledge"], [])
        self.assertEqual(status_of(result), "semantic_search_unavailable")
        self.assertIn("search_keywords", result)
        vector.query.assert_not_called()

    def test_database_error_is_not_reported_as_a_model_failure(self):
        vector = MagicMock()
        vector.query.side_effect = RuntimeError("db down")
        with (
            patch.object(module.VectorStore, "get_embedding_vector", return_value=vector),
            patch.object(module, "get_model_instance_by_model_workspace_id", side_effect=self.get_model),
            self.assertLogs("max_kb", "ERROR"),
        ):
            self.assertIn("db down", self.tools(self.knowledge)["search_knowledge"].invoke({"query": "q"}))

    def test_unauthorized_knowledge_is_hidden_and_revocation_applies_immediately(self):
        restricted, public = self.knowledge
        restricted.meta = {"authentication": True}
        restricted.save()
        self.assertEqual(self.tools([restricted]), {})
        tools = self.tools(self.knowledge)
        self.assertNotIn(str(restricted.id), tools["search_knowledge"].description)
        self.assertIn("not found", tools["read_paragraph"].invoke({"paragraph_id": str(self.paragraphs[0][0].id)}))

        public.meta = {"authentication": True}
        public.save()
        result, vector = self.search(tools["search_knowledge"], [])
        self.assertEqual(status_of(result), "no_results")
        vector.query.assert_not_called()

    def test_blend_search_runs_against_the_vector_store(self):
        for index, item in enumerate(self.paragraphs[0]):
            Embedding.objects.create(
                id=str(uuid4()),
                source_id=str(item.id),
                source_type=SourceType.PARAGRAPH.value,
                knowledge=item.knowledge,
                document=item.document,
                paragraph=item,
                embedding=[1.0, 0.0] if index == 1 else [0.0, 1.0],
                meta={},
            )
        model = SimpleNamespace(embed_query=lambda _: [1.0, 0.0], supports_image_embedding=lambda: False)
        tool = self.tools(self.knowledge[:1])["search_knowledge"]
        with (
            patch.object(module.VectorStore, "get_embedding_vector", return_value=PGVector()),
            patch.object(module, "get_model_instance_by_model_workspace_id", return_value=model),
        ):
            result = tool.invoke({"query": "refund"})
        # 正交向量得分为 0，低于阈值
        self.assertEqual(re.findall(r"^1- .*", result, re.MULTILINE), ["1- kb 0 p1"])

    def test_node_with_only_knowledge_runs_as_agent(self):
        params = {"model_id": "m", "model_params_setting": {}, "system": "Be brief.", "prompt": "q"}
        params["skill_knowledge_ids"] = [str(self.knowledge[0].id)]
        node = Node("ai", AIChatNode.type, 0, 0, {"stepName": "AI", "node_data": params})
        manager = WorkflowManage(
            Workflow([node], []),
            {"application_id": "app", "chat_id": "chat", "workspace_id": "default"},
            WorkflowType.APPLICATION,
            MagicMock(),
            lambda _, manager: AIChatNode(node, manager, get_node_parameters),
        )
        node_module = "application.workflow.nodes.ai_chat_node.ai_chat_node"
        with (
            patch(f"{node_module}.get_model_instance_by_model_workspace_id"),
            patch(f"{node_module}.create_agent") as create,
        ):
            manager.start_node.execute()
        system, tools = create.call_args.args[1], create.call_args.args[7]
        self.assertTrue(system.content.startswith("Be brief.\n\n## Knowledge base retrieval"))
        self.assertEqual(
            [tool.name for tool in tools], ["search_knowledge", "search_keywords", "read_paragraph", "read_context"]
        )

    def test_keyword_pages_are_complete_and_stable_in_the_database(self):
        items = self.paragraphs[0] + self.paragraphs[1]
        for item in items:
            embedding = Embedding.objects.create(
                id=str(uuid4()),
                source_id=str(item.id),
                source_type=SourceType.PARAGRAPH.value,
                knowledge=item.knowledge,
                document=item.document,
                paragraph=item,
                meta={},
            )
            Embedding.objects.filter(id=embedding.id).update(
                search_vector=SearchVector(Value("e1024"), config="simple")
            )
        tool = self.tools(self.knowledge)["search_keywords"]
        found, offset, pages = [], 0, 0
        with patch.object(module.VectorStore, "get_embedding_vector", return_value=PGVector()):
            while offset is not None:
                page = tool.invoke({"keywords": "E1024", "limit": 4, "offset": offset})
                found += ids_of(page)
                more = re.search(r"next_offset=(\d+)", page)
                offset, pages = int(more.group(1)) if more else None, pages + 1
            missing = tool.invoke({"keywords": "absent"})
        self.assertEqual(pages, 2)
        self.assertEqual(len(found), len(items))
        self.assertEqual(set(found), {str(item.id) for item in items})
        self.assertEqual(status_of(missing), "no_results")

    def test_read_paragraph_by_lines(self):
        read = self.tools(self.knowledge)["read_paragraph"]
        item = self.paragraphs[0][1]
        item.content = "\n".join(f"line {i}" for i in range(1, 251))
        item.save()
        page = read.invoke({"paragraph_id": str(item.id), "start_line": 50, "line_count": 2})
        self.assertEqual(
            page,
            f"[{item.id}] kb 0.md, title: t1, lines 50-51 of 250\n50- line 50\n51- line 51\n"
            "[continues at start_line=52]",
        )
        self.assertNotIn("continues", read.invoke({"paragraph_id": str(item.id), "start_line": 249}))
        self.assertIn("250 lines", read.invoke({"paragraph_id": str(item.id), "start_line": 251}))

        # 字数先到上限时在行尾停止，续读不丢内容
        item.content = "\n".join(["x" * 150] * 100)
        item.save()
        page = read.invoke({"paragraph_id": str(item.id)})
        self.assertIn(f"[continues at start_line={module.MAX_PASSAGE_LENGTH // 150 + 1}]", page)

        # 从表格中间读取时附带表头
        item.content = "| a |\n| --- |\n| 1 |\n| 2 |\n| 3 |"
        item.save()
        page = read.invoke({"paragraph_id": str(item.id), "start_line": 5})
        self.assertEqual(page.split("\n")[1:], ["1- | a |", "2- | --- |", "--", "5- | 3 |"])

    def test_miscopied_id_is_corrected_only_by_a_unique_returned_tail(self):
        tools = self.tools(self.knowledge)
        read = tools["read_paragraph"]
        item, other = self.paragraphs[0][:2]
        wrong = "00000000-0000-7000-8000-" + str(item.id)[-12:]
        # 未返回过的分段不参与纠正
        self.assertIn("error: Passage not found", read.invoke({"paragraph_id": wrong}))
        self.search(tools["search_knowledge"], [[item, other], []])
        self.assertIn(f"[{item.id}]", read.invoke({"paragraph_id": wrong}))
        self.assertIn(f"[{item.id}]", read.invoke({"paragraph_id": f"[{item.id}]"}))
        error = read.invoke({"paragraph_id": str(item.id)[:-1] + "x"})
        self.assertIn(f"- {other.id} kb 0.md", error)
        # 纠正后仍需鉴权
        self.knowledge[0].meta = {"authentication": True}
        self.knowledge[0].save()
        self.assertIn("error: Passage not found", read.invoke({"paragraph_id": wrong}))

    def test_read_context_excludes_the_passage_and_keeps_adjoining_text(self):
        read = self.tools(self.knowledge)["read_context"]
        first, middle, last = self.paragraphs[0]
        first.content = last.content = "\n".join(f"{i} " + "x" * 100 for i in range(1, 51))
        first.save()
        last.save()
        header, before, after = read.invoke({"paragraph_id": str(middle.id), "before": 3}).split("\n\n")
        self.assertEqual(header, "kb 0.md, passage 2 of 3")
        self.assertTrue(before.startswith(f"[before: {first.id}] title: t0, 50 lines\n"))
        self.assertIn("\n50- 50 ", before)
        self.assertNotIn("\n1- ", before)
        self.assertRegex(before, r"\[excerpt: lines \d+-50 of 50\]")
        self.assertTrue(after.startswith(f"[after: {last.id}] title: t2, 50 lines\n1- 1 "))
        result = read.invoke({"paragraph_id": str(last.id), "before": 2, "after": 2})
        self.assertEqual(ids_of(result), [str(first.id), str(middle.id)])


class SkillKnowledgeReferenceTests(SimpleTestCase):
    @staticmethod
    def node():
        data = {"skill_knowledge_ids": ["kb"], "skill_knowledge_list": [{"id": "kb"}]}
        return {"type": "ai-chat-node", "properties": {"node_data": data}}

    def test_references_are_mapped_and_cleared_on_import(self):
        mappings = get_workflow_resource({"nodes": [self.node()]}, get_node_handle_callback("APPLICATION", "app"))
        self.assertEqual([(m.target_type, m.target_id) for m in mappings], [("KNOWLEDGE", "kb")])
        for handler in (hand_application_node, hand_tool_node, hand_tool_workflow_node, hand_knowledge_node):
            node = self.node()
            handler(node, {})
            data = node["properties"]["node_data"]
            self.assertEqual((data["skill_knowledge_ids"], data["skill_knowledge_list"]), ([], []))
