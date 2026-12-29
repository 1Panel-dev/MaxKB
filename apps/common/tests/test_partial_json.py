"""Partial JSON completion for streamed LLM tool-call arguments."""

from django.test import SimpleTestCase

from common.utils.partial_json import complete_json, parse_partial_json


class PartialJsonTests(SimpleTestCase):
    def test_truncated_arguments_are_completed(self):
        self.assertEqual(parse_partial_json('{"query": "MaxKB", "top_k": 5'), {"query": "MaxKB", "top_k": 5})
        self.assertEqual(complete_json('{"query": "MaxKB"'), '{"query": "MaxKB"}')

    def test_deeply_nested_truncated_arguments_raise_value_error(self):
        # Malformed model output cut off inside repeated '[' nesting must not
        # leak RecursionError: callers only catch ValueError for their fallback.
        arguments = '{"query": ' + "[" * 5000
        with self.assertRaises(ValueError):
            parse_partial_json(arguments)
        with self.assertRaises(ValueError):
            complete_json(arguments)
