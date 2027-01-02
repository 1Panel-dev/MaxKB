from django.test import SimpleTestCase

from application.workflow.nodes.parameter_extraction_node.parameter_extraction_node import _json_loads

VARIABLE_LIST = [{"field": "name"}, {"field": "age"}]
EMPTY_RESULT = {"name": None, "age": None}


class ParameterExtractionJsonLoadsTests(SimpleTestCase):
    def test_plain_object_is_returned(self):
        self.assertEqual(_json_loads('{"name": "alice", "age": 30}', VARIABLE_LIST), {"name": "alice", "age": 30})

    def test_object_in_code_fence_is_returned(self):
        self.assertEqual(
            _json_loads('```json\n{"name": "alice", "age": 30}\n```', VARIABLE_LIST),
            {"name": "alice", "age": 30},
        )

    def test_non_object_json_falls_back_to_null_fields(self):
        # 合法 JSON 但不是对象时，execute() 按 dict 遍历结果会 AttributeError，
        # 应与无法解析一样回退为全 null，而不是让节点崩溃
        for response in ("[]", '"hello"', "123", "true", "null"):
            with self.subTest(response=response):
                self.assertEqual(_json_loads(response, VARIABLE_LIST), EMPTY_RESULT)

    def test_object_wrapped_in_array_is_extracted(self):
        self.assertEqual(
            _json_loads('[{"name": "alice", "age": 30}]', VARIABLE_LIST),
            {"name": "alice", "age": 30},
        )

    def test_unparseable_response_falls_back_to_null_fields(self):
        self.assertEqual(_json_loads("not json", VARIABLE_LIST), EMPTY_RESULT)
        self.assertEqual(_json_loads("", VARIABLE_LIST), EMPTY_RESULT)
        self.assertEqual(_json_loads(None, VARIABLE_LIST), EMPTY_RESULT)
