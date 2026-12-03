import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from django.test import SimpleTestCase

from application.workflow.nodes.form_node.form_node import FormNode, FormNodeSerializer


def _text_field(name):
    return {"field": name, "label": name, "input_type": "TextInput", "required": True, "default_value": ""}


class FormNodeReferenceTests(SimpleTestCase):
    def setUp(self):
        self.reference_value = [_text_field("name")]
        self.workflow = MagicMock()
        self.workflow.get_parameters.return_value = {}
        self.workflow.get_reference_field.side_effect = lambda node_id, fields: self.reference_value
        self.workflow.generate_prompt.side_effect = lambda prompt: prompt
        self.params = {
            "form_field_type": "referencing",
            "form_field_reference": ["tool-node", "result"],
            "form_field_list": [_text_field("custom")],
            "form_content_format": "{{form}}",
        }

    def _execute(self):
        node = FormNode(
            SimpleNamespace(id="form", properties={"stepName": "Form"}), self.workflow, lambda _: self.params
        )
        node.complete = MagicMock()
        node.execute()
        return node.data["form_field_list"]

    def test_old_workflow_defaults_to_custom(self):
        serializer = FormNodeSerializer(data={"form_field_list": [], "form_content_format": "{{form}}"})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["form_field_type"], "custom")
        self.assertEqual(serializer.validated_data["form_field_reference"], [])

    def test_custom_uses_configured_fields(self):
        self.params["form_field_type"] = "custom"

        self.assertEqual([field["field"] for field in self._execute()], ["custom"])
        self.workflow.get_reference_field.assert_not_called()

    def test_referencing_uses_referenced_field_list(self):
        self.assertEqual([field["field"] for field in self._execute()], ["name"])
        self.workflow.get_reference_field.assert_called_once_with("tool-node", ["result"])

    def test_referencing_parses_json_string(self):
        self.reference_value = json.dumps([_text_field("email")])

        self.assertEqual([field["field"] for field in self._execute()], ["email"])

    def test_referencing_ignores_invalid_value(self):
        for value in ["not json", {"field": "name"}, None, [1, "x"]]:
            with self.subTest(value=value):
                self.reference_value = value
                self.assertEqual(self._execute(), [])

    def test_referencing_does_not_mutate_upstream_value(self):
        self.reference_value = [
            {**_text_field("name"), "label": {"label": "Name", "input_type": "TooltipLabel", "attrs": {"tooltip": "x"}}}
        ]
        self.workflow.generate_prompt.side_effect = lambda prompt: f"rendered {prompt}"

        self._execute()

        self.assertEqual(self.reference_value[0]["label"]["label"], "Name")
