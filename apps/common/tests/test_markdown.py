import time

from django.test import SimpleTestCase

from common.utils.common import markdown_to_plain_text


class MarkdownToPlainTextTestCase(SimpleTestCase):
    def test_removes_embedded_markup_contents(self):
        cases = {
            'before <audio src="clip.mp3">audio fallback</audio> after': "before after",
            'before <video src="clip.mp4">video fallback</video> after': "before after",
            'before <form_rander>{"label":"private"}</form_rander> after': "before after",
        }

        for markup, expected in cases.items():
            with self.subTest(markup=markup):
                self.assertEqual(markdown_to_plain_text(markup), expected)

    def test_processes_markdown_urls_containing_square_brackets(self):
        cases = {
            "before [text](/chat/[app]/x?values=[1]) after": "before text after",
            "before ![alt](/chat/[app]/image.png) after": "before after",
        }

        for markup, expected in cases.items():
            with self.subTest(markup=markup):
                self.assertEqual(markdown_to_plain_text(markup), expected)

    def test_removes_fenced_code_blocks_but_keeps_inline_code_text(self):
        cases = {
            "before\n```python\nprint('hello')\n```\nafter": "before after",
            "before\n~~~\nprint('hello')\n~~~\nafter": "before after",
            "before\n```python\nprint('hello')": "before",
            "before `inline code` after": "before inline code after",
            "before\n```\n`nested` and **bold**\n```\nafter `kept`": "before after kept",
        }
        for markup, expected in cases.items():
            with self.subTest(markup=markup):
                self.assertEqual(markdown_to_plain_text(markup), expected)

    def test_pathological_markup_does_not_trigger_quadratic_backtracking(self):
        cases = {
            "[" * 16384: "[" * 16384,
            "<audio" + " " * (16384 - len("<audio")): "<audio",
            "<" * 16384: "<" * 16384,
            "![" * 8192: "![" * 8192,
            "[x](" * 4096: "[x](" * 4096,
            "![x](" * 3276: "![x](" * 3276,
            "<form_rander>" * 1024: "",
            "<img" * 4096: "<img" * 4096,
            "```" + "a" * 16384: "",
            "~~~" + "a" * 16384: "",
        }

        started = time.perf_counter()
        for markup, expected in cases.items():
            with self.subTest(markup=markup[:16]):
                self.assertEqual(markdown_to_plain_text(markup), expected)

        self.assertLess(time.perf_counter() - started, 1)
