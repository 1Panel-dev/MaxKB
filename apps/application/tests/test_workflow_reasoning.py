"""Offline checks for the shared workflow message parser."""

from types import SimpleNamespace
from unittest import TestCase

from langchain_core.messages import AIMessage, AIMessageChunk

from application.workflow.tools import Reasoning, to_reasoning_chunk


class WorkflowReasoningTests(TestCase):
    def setUp(self):
        self.parser = Reasoning("<think>", "</think>")

    def assert_chunk(self, content, text="", reasoning="", **kwargs):
        chunk = AIMessageChunk(content=content, **kwargs)
        before = chunk.model_dump()
        result = self.parser.get_reasoning_content(chunk)
        self.assertEqual(result, {"content": text, "reasoning_content": reasoning})
        self.assertEqual(chunk.model_dump(), before)

    def test_gemini_blocks_preserve_text_and_ignore_signatures_and_media(self):
        self.assert_chunk(
            [
                {"type": "thinking", "thinking": "步骤", "signature": "signature", "index": 0},
                {"type": "text", "text": "Hello", "extras": {"signature": "signature"}, "index": 1},
                {"type": "image", "url": "data:image/png;base64,AA=="},
                " world",
            ],
            text="Hello world",
            reasoning="步骤",
            response_metadata={"model_provider": "google_genai"},
        )
        self.assertEqual(self.parser.content, "Hello world")
        self.assertEqual(self.parser.reasoning_content, "步骤")

    def test_empty_and_non_text_chunks_preserve_buffered_answer(self):
        self.assert_chunk([{"type": "text", "text": "你好"}])
        self.assert_chunk([])
        self.assert_chunk([{"type": "tool_use", "id": "call", "name": "lookup", "input": {}}])
        self.parser.get_reasoning_content(SimpleNamespace(content=None))
        self.assertEqual(self.parser.get_end_reasoning_content(), {"content": "你好", "reasoning_content": ""})
        self.assertEqual(self.parser.get_end_reasoning_content(), {"content": "", "reasoning_content": ""})
        self.assertEqual(self.parser.content, "你好")

    def test_reasoning_only_then_answer_without_inline_tags(self):
        self.parser = Reasoning(None, None)
        self.assert_chunk([{"type": "thinking", "text": "A"}], reasoning="A")
        self.assert_chunk([{"type": "reasoning", "text": "B"}], reasoning="B")
        self.assert_chunk([{"type": "reasoning", "reasoning": "C"}, "OK"], text="OK", reasoning="C")
        self.assertEqual(self.parser.reasoning_content, "ABC")

    def test_custom_tags_split_across_strings_and_blocks(self):
        self.parser = Reasoning("[start]", "[end]")
        self.assert_chunk("[sta")
        self.assert_chunk([{"type": "text", "text": "rt]A[en"}])
        self.assert_chunk([])
        self.assert_chunk("d]answer", text="answer", reasoning="A")
        self.assert_chunk(" more", text=" more")

    def test_inline_and_explicit_reasoning_keep_order_across_chunk_boundaries(self):
        blocks = [
            {"type": "text", "text": "<think>A"},
            {"type": "reasoning", "reasoning": "B"},
            {"type": "text", "text": "C</th"},
            {"type": "thinking", "thinking": "D"},
            {"type": "text", "text": "ink>OK"},
        ]
        for chunks in ([blocks], [[block] for block in blocks]):
            with self.subTest(chunks=chunks):
                parser = Reasoning("<think>", "</think>")
                results = [parser.get_reasoning_content(AIMessageChunk(content=chunk)) for chunk in chunks]
                results.append(parser.get_end_reasoning_content())
                self.assertEqual("".join(result["content"] for result in results), "OK")
                self.assertEqual("".join(result["reasoning_content"] for result in results), "ABCD")
                self.assertEqual(parser.reasoning_content, "ABCD")

    def test_metadata_has_priority_without_duplicating_reasoning(self):
        self.assert_chunk(
            [{"type": "thinking", "thinking": "A"}, {"type": "text", "text": "<think>A</think>OK"}],
            text="OK",
            reasoning="A",
            additional_kwargs={"reasoning_content": "A", "reasoning": "unused"},
        )
        self.assertEqual(self.parser.reasoning_content, "A")

    def test_metadata_overrides_inline_reasoning_with_split_closing_tag(self):
        self.assert_chunk("<think>A</th", reasoning="A", additional_kwargs={"reasoning_text": "A"})
        self.assert_chunk("ink>answer", text="answer")
        self.assertEqual(self.parser.reasoning_content, "A")

    def test_reading_unrecognized_provider_blocks_does_not_change_their_index(self):
        chunk = AIMessageChunk(
            content=[{"type": "unknown", "index": 3, "text": "hidden"}],
            response_metadata={"model_provider": "anthropic"},
        )
        before = chunk.model_dump()
        self.assertEqual(to_reasoning_chunk(chunk), (None, None))
        self.assertEqual(chunk.model_dump(), before)

    def test_complete_message_and_unfinished_tag(self):
        message = AIMessage(content=[{"type": "text", "text": "<think>1 < 2</th"}])
        first = self.parser.get_reasoning_content(message)
        last = self.parser.get_end_reasoning_content()
        self.assertEqual(first["reasoning_content"] + last["reasoning_content"], "1 < 2</th")
        self.assertEqual(self.parser.reasoning_content, "1 < 2</th")
        self.assertEqual(self.parser.content, "")
