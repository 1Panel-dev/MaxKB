from common.utils.common import encryption
from django.test import SimpleTestCase


class EncryptionMaskTests(SimpleTestCase):
    def test_empty_value_is_fully_masked(self):
        self.assertEqual(encryption(""), "***************")

    def test_short_secret_is_fully_masked(self):
        for value in ("a", "ab", "ollama", "12345678"):
            with self.subTest(value=value):
                self.assertEqual(encryption(value), "***************")

    def test_longer_secret_keeps_prefix_and_suffix(self):
        self.assertEqual(encryption("1234567890"), "1234***************90")
