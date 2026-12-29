"""Workflow runtime robustness: reasoning tags, regex compare, loop array type."""

from unittest import TestCase

from langchain_core.messages import AIMessageChunk

from application.workflow.compare.regex_compare import RegexCompare
from application.workflow.nodes.loop_node.loop_node import _generate_loop_array
from application.workflow.tools import Reasoning
from common.exception.app_exception import AppApiException


class ReasoningLeadingWhitespaceTests(TestCase):
    def _feed(self, parser, *chunks):
        results = [parser.get_reasoning_content(AIMessageChunk(content=chunk)) for chunk in chunks]
        results.append(parser.get_end_reasoning_content())
        return (
            "".join(result["content"] for result in results),
            "".join(result["reasoning_content"] for result in results),
        )

    def test_leading_newline_before_think_tag(self):
        content, reasoning = self._feed(Reasoning("<think>", "</think>"), "\n<think>A</think>OK")
        self.assertEqual((content, reasoning), ("OK", "A"))

    def test_leading_whitespace_split_across_chunks(self):
        content, reasoning = self._feed(Reasoning("<think>", "</think>"), "\n  ", "<think>A</th", "ink>OK")
        self.assertEqual((content, reasoning), ("OK", "A"))

    def test_leading_whitespace_answer_is_preserved(self):
        content, reasoning = self._feed(Reasoning("<think>", "</think>"), "\n\n", "hello")
        self.assertEqual((content, reasoning), ("\n\nhello", ""))


class RegexCompareTests(TestCase):
    def test_invalid_regex_returns_false_instead_of_crashing(self):
        compare = RegexCompare()
        self.assertFalse(compare.compare("abc", "regex", "["))
        self.assertFalse(compare.compare("abc", "regex", "("))

    def test_valid_regex_still_matches(self):
        compare = RegexCompare()
        self.assertTrue(compare.compare("abc123", "regex", r"[a-z]+\d+"))
        self.assertFalse(compare.compare("abc", "regex", r"\d+"))


class LoopArrayTypeTests(TestCase):
    def test_non_array_values_raise_clear_error(self):
        for value in ("abc", {"a": 1}, 123, None):
            with self.subTest(value=value):
                with self.assertRaises(AppApiException):
                    list(_generate_loop_array(value))

    def test_list_and_tuple_still_iterate(self):
        self.assertEqual(list(_generate_loop_array(["a", "b"])), [("a", 0), ("b", 1)])
        self.assertEqual(list(_generate_loop_array(("a",))), [("a", 0)])
