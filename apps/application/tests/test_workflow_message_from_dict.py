from django.test import SimpleTestCase

from application.workflow.message.aggregator import AggregationManager, AggregatorFactory
from application.workflow.message.struct.content import NodeInfo, Position
from application.workflow.message.struct.echarts_content import EchartsContent
from application.workflow.message.struct.failure_content import FailureContent
from application.workflow.message.struct.file_content import FileContent
from application.workflow.message.struct.form_content import FormContent
from application.workflow.message.struct.html_content import HtmlContent
from application.workflow.message.struct.reasoning_content import ReasoningContent
from application.workflow.message.struct.text_content import TextContent
from application.workflow.message.struct.tool_content import ToolContent
from application.workflow.message.struct.usage_content import UsageContent
from application.workflow.status import Status


def node_info():
    return NodeInfo("node-1", "AI Chat", Status.RUNNING)


def position():
    return Position("node-1", 0, Position("loop-1", 2))


def samples():
    info, pos = node_info(), position()
    return [
        TextContent("t1", "hello", Status.RUNNING, info, pos, source="llm"),
        ReasoningContent("r1", "thinking", Status.RUNNING, info, pos),
        ToolContent("tool1", "search", '{"q": 1}', "result", Status.SUCCESS, info, pos),
        FormContent("f1", [{"field": "name"}], "{{ form }}", True, Status.SUCCESS, info, pos, {"name": "a"}),
        HtmlContent("h1", "<p>x</p>", Status.SUCCESS, info, pos),
        FileContent("file1", [{"file_id": "a", "name": "a.png"}], Status.SUCCESS, info, pos),
        EchartsContent("e1", "option = {}", Status.SUCCESS, info, None),
        FailureContent("x1", "boom", Status.SUCCESS, None, None, extra={"code": 1002}),
    ]


class ContentFromDictTests(SimpleTestCase):
    def test_round_trip_keeps_every_field(self):
        for content in samples():
            with self.subTest(type=type(content).__name__):
                restored = AggregatorFactory.content_from_dict(content.to_dict())
                self.assertIs(type(restored), type(content))
                self.assertEqual(restored.to_dict(), content.to_dict())

    def test_nested_objects_are_restored(self):
        restored = AggregatorFactory.content_from_dict(samples()[0].to_dict())
        self.assertIsInstance(restored.node_info, NodeInfo)
        self.assertIs(restored.status, Status.RUNNING)
        self.assertIsInstance(restored.position.children, Position)
        self.assertEqual(restored.extra, {"source": "llm"})

    def test_every_aggregatable_type_can_be_restored(self):
        restorable = set(AggregatorFactory._content_classes.values())
        self.assertEqual(restorable, set(AggregatorFactory._aggregators))

    def test_non_aggregatable_types_are_skipped(self):
        usage = UsageContent("u", {"input_tokens": 1}, node_info(), position())
        self.assertIsNone(AggregatorFactory.content_from_dict(usage.to_dict()))
        self.assertIsNone(AggregatorFactory.content_from_dict("not a dict"))
        self.assertIsNone(AggregatorFactory.content_from_dict({"type": "UNKNOWN"}))


class AggregateDictTests(SimpleTestCase):
    def stream(self):
        info, pos = node_info(), position()
        return [
            ReasoningContent("r1", "let me ", Status.RUNNING, info, pos),
            TextContent("t1", "Hel", Status.RUNNING, info, pos),
            ReasoningContent("r1", "think", Status.SUCCESS, info, pos),
            ToolContent("tool1", "search", '{"q"', "", Status.RUNNING, info, pos),
            UsageContent("t1", {"input_tokens": 3}, info, pos),
            ToolContent("tool1", "", ": 1}", "found", Status.SUCCESS, info, pos),
            FileContent("file1", [{"file_id": "a", "url": "/old"}], Status.RUNNING, info, pos),
            FileContent("file1", [{"file_id": "a", "url": "/new"}, {"file_id": "b"}], Status.SUCCESS, info, pos),
            TextContent("t1", "lo", Status.SUCCESS, info, pos),
        ]

    def test_same_result_as_aggregating_objects(self):
        expected = AggregationManager()
        for chunk in self.stream():
            expected.aggregate(chunk)
        actual = AggregationManager()
        for chunk in self.stream():
            actual.aggregate_dict(chunk.to_dict())
        self.assertEqual(actual.get_contents(), expected.get_contents())
        text = next(m for m in actual.get_contents() if m["type"] == "TEXT")
        self.assertEqual(text["content"], "Hello")

    def test_failure_is_kept_after_answer(self):
        manager = AggregationManager()
        manager.aggregate(TextContent("t1", "partial", Status.RUNNING, node_info(), position()))
        manager.aggregate(FailureContent("x1", "bo", Status.SUCCESS, None, None, extra={"code": 1}))
        manager.aggregate(FailureContent("x1", "om", Status.SUCCESS, None, None))
        manager.aggregate(FailureContent("x2", "other", Status.SUCCESS, None, None))
        contents = manager.get_contents()
        self.assertEqual([m["type"] for m in contents], ["TEXT", "FAILURE", "FAILURE"])
        self.assertEqual([m["content"] for m in contents], ["partial", "boom", "other"])
        self.assertEqual(contents[1]["extra"], {"code": 1})
