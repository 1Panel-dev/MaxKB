from django.test import SimpleTestCase

from common.utils.common import filter_special_character


class FilterSpecialCharacterTestCase(SimpleTestCase):
    def test_removes_real_nul_characters(self):
        self.assertEqual(filter_special_character("a\x00b\x00c"), "abc")

    def test_keeps_literal_unicode_escape_text(self):
        self.assertEqual(filter_special_character(r"a\u0000b"), r"a\u0000b")

    def test_plain_text_unchanged(self):
        self.assertEqual(filter_special_character("hello world"), "hello world")
