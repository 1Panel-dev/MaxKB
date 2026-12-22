from types import SimpleNamespace
from unittest import TestCase

from application.workflow.tools import Reasoning


class WorkflowReasoningTests(TestCase):
    def setUp(self):
        self.parser = Reasoning("<think>", "</think>")

    def assert_chunk(self, content, text="", reasoning=""):
        result = self.parser.get_reasoning_content(SimpleNamespace(content=content))
        self.assertEqual(result, {"content": text, "reasoning_content": reasoning})

    def test_empty_chunks_do_not_interrupt_buffered_text(self):
        self.assert_chunk("Hi")
        self.assert_chunk([])
        self.assert_chunk(None)
        self.assertEqual(self.parser.get_end_reasoning_content(), {"content": "Hi", "reasoning_content": ""})

    def test_gemini_content_blocks_keep_reasoning_separate_from_text(self):
        self.assert_chunk(
            [
                {"type": "thinking", "thinking": "first"},
                {"type": "text", "text": "Hello"},
                {"type": "reasoning", "reasoning": " second"},
                " world",
            ],
            text="Hello world",
            reasoning="first second",
        )
        self.assertEqual(self.parser.content, "Hello world")
        self.assertEqual(self.parser.reasoning_content, "first second")

    def test_reasoning_only_chunk_followed_by_text(self):
        self.assert_chunk([{"type": "thinking", "text": "one"}], reasoning="one")
        self.assert_chunk([{"type": "reasoning", "text": "two"}], reasoning="two")
        self.assert_chunk([{"type": "text", "text": "result!"}], text="result!")
        self.assert_chunk(" more", text=" more")
        self.assertEqual(self.parser.reasoning_content, "onetwo")
        self.assertEqual(self.parser.content, "result! more")

    def test_blocks_without_tag_parsing(self):
        self.parser = Reasoning(None, None)
        self.assert_chunk(
            [{"type": "thinking", "thinking": "step"}, {"type": "text", "text": "ok"}],
            text="ok",
            reasoning="step",
        )

    def test_unknown_blocks_are_not_rendered_as_text(self):
        self.assert_chunk([{"type": "image", "url": "data:image/png;base64,AA=="}])
        self.assert_chunk("answer!", text="answer!")

    def test_inline_tags_split_between_string_chunks(self):
        self.assert_chunk("<thi")
        self.assert_chunk("nk>step</th")
        self.assert_chunk("ink>answer", text="answer", reasoning="step")

    def test_inline_tags_and_explicit_reasoning_in_one_chunk(self):
        self.assert_chunk(
            [{"type": "reasoning", "reasoning": "one "}, {"type": "text", "text": "<think>two</think>answer"}],
            text="answer",
            reasoning="one two",
        )
        self.assertEqual(self.parser.reasoning_content, "one two")
