from typing import Any
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from application.workflow.nodes.ai_chat_node.tools.base import build_schema, get_type
from application.workflow.nodes.tool_lib_node import tool_lib_node
from application.workflow.nodes.tool_node import tool_node
from application.workflow.nodes.tool_node.tool_node import InputField
from common.utils.common import common_convert_value


class CommonConvertAnyValueTests(SimpleTestCase):
    def test_string_is_not_parsed(self):
        for value in ('{"a": 1}', "[1, 2]", "123", "true", "hello", ""):
            with self.subTest(value=value):
                self.assertEqual(common_convert_value("any", value), value)

    def test_non_string_value_is_kept(self):
        value = {"a": [1, 2]}
        self.assertIs(common_convert_value("any", value), value)
        self.assertIsNone(common_convert_value("any", None))


class ValidReferenceAnyValueTests(SimpleTestCase):
    def test_any_passes_reference_value_without_error_log(self):
        for module in (tool_node, tool_lib_node):
            with self.subTest(module=module.__name__), patch.object(module, "maxkb_logger") as logger:
                for value in ({"a": 1}, [1], "text", 1, None):
                    self.assertEqual(module.valid_reference_value("any", value, "field"), value)
                logger.error.assert_not_called()


class ToolNodeInputFieldTypeTests(SimpleTestCase):
    def _field(self, _type):
        return {"name": "x", "is_required": False, "type": _type, "source": "custom", "value": "1"}

    # InputField.is_valid 校验失败直接抛出 ValidationError
    def test_any_type_is_accepted(self):
        InputField(data=self._field("any")).is_valid()

    def test_unknown_type_is_rejected(self):
        for _type in ("anything", "integer", "string_list"):
            with self.subTest(_type=_type), self.assertRaises(ValidationError) as context:
                InputField(data=self._field(_type)).is_valid()
            self.assertIn("type", context.exception.detail)


class AIChatToolSchemaAnyTypeTests(SimpleTestCase):
    def test_any_maps_to_typing_any(self):
        self.assertIs(get_type("any"), Any)

    def test_schema_accepts_any_value(self):
        schema = build_schema({"payload": (get_type("any"), ...)})
        for value in ({"a": 1}, [1], "text", 1):
            self.assertEqual(schema(payload=value).payload, value)
