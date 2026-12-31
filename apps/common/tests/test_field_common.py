"""Custom serializer fields reject wrong-typed values with a validation error."""

from django.test import SimpleTestCase
from rest_framework import serializers

from common.field.common import FunctionField, InstanceField, ObjectField


class ObjectFieldTests(SimpleTestCase):
    def test_accepts_listed_types(self):
        field = ObjectField(model_type_list=[str, list])
        self.assertEqual(field.to_internal_value("ok"), "ok")
        self.assertEqual(field.to_internal_value(["ok"]), ["ok"])

    def test_wrong_type_raises_validation_error_not_assertion_error(self):
        # Field.fail() takes an error_messages key; passing the message text
        # itself raised AssertionError, escaping serializer validation as a 500.
        field = ObjectField(model_type_list=[str, list])
        for value in ({"a": 1}, 42, True):
            with self.subTest(value=value):
                with self.assertRaises(serializers.ValidationError):
                    field.to_internal_value(value)

    def test_wrong_type_fails_serializer_validation(self):
        class VariableSerializer(serializers.Serializer):
            value = ObjectField(required=True, model_type_list=[str, list])

        serializer = VariableSerializer(data={"value": {"a": 1}})
        self.assertFalse(serializer.is_valid())
        self.assertIn("value", serializer.errors)


class InstanceFieldTests(SimpleTestCase):
    def test_wrong_type_raises_validation_error(self):
        field = InstanceField(model_type=str)
        self.assertEqual(field.to_internal_value("ok"), "ok")
        with self.assertRaises(serializers.ValidationError):
            field.to_internal_value(42)


class FunctionFieldTests(SimpleTestCase):
    def test_non_callable_raises_validation_error(self):
        field = FunctionField()
        self.assertIs(field.to_internal_value(len), len)
        with self.assertRaises(serializers.ValidationError):
            field.to_internal_value("not-callable")
