from django.test import SimpleTestCase

from common.utils.common import common_convert_value


class CommonConvertValueBooleanTests(SimpleTestCase):
    def test_false_strings_with_whitespace_stay_false(self):
        # Tool parameters rendered from prompt templates can carry surrounding
        # whitespace/newlines; " false " must not silently become True.
        for value in ("false", " false ", "false\n", "False", "0", "no", "off", "[]", ""):
            with self.subTest(value=value):
                self.assertIs(common_convert_value("boolean", value), False)

    def test_true_strings(self):
        for value in ("true", " true ", "True", "1", "yes", "on"):
            with self.subTest(value=value):
                self.assertIs(common_convert_value("boolean", value), True)

    def test_unrecognized_boolean_string_raises_type_error(self):
        # Previously any non-empty string other than the false list became
        # True, so a typo silently enabled the tool parameter.
        with self.assertRaises(Exception):
            common_convert_value("boolean", "banana")

    def test_non_string_values_keep_truthiness(self):
        self.assertIs(common_convert_value("boolean", True), True)
        self.assertIs(common_convert_value("boolean", False), False)
        self.assertIs(common_convert_value("boolean", 0), False)
        self.assertIs(common_convert_value("boolean", 1), True)
        self.assertIs(common_convert_value("boolean", []), False)

    def test_other_types_unchanged(self):
        self.assertEqual(common_convert_value("int", "3"), 3)
        self.assertEqual(common_convert_value("float", "1.5"), 1.5)
        self.assertEqual(common_convert_value("dict", '{"a": 1}'), {"a": 1})
        self.assertEqual(common_convert_value("array", "[1, 2]"), [1, 2])
        self.assertIsNone(common_convert_value("boolean", None))
