from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from application.workflow.execution_details import trim_for_details
from application.workflow.i_node import INode
from application.workflow.nodes.tool_lib_node.tool_lib_node import ToolLibNode
from application.workflow.nodes.variable_assign_node.variable_assign_node import VariableAssignNode


def _messages(count, content_length=2000):
    return [{"type": "USER", "content": f"{i}:" + "x" * content_length} for i in range(count)]


def _config(**values):
    """固定精简配置,不依赖默认值:阈值 1000 字符、列表 3 项、字符串 50 字"""
    config = {
        "WORKFLOW_DETAILS_TRIM_THRESHOLD": 1000,
        "WORKFLOW_DETAILS_MAX_LIST_ITEMS": 3,
        "WORKFLOW_DETAILS_MAX_STR_LENGTH": 50,
        **values,
    }
    return patch("application.workflow.execution_details.CONFIG.get", side_effect=lambda key, default: config[key])


def _details(node):
    with patch.object(INode, "get_details", return_value={}):
        return node.get_details()


class TrimForDetailsTests(SimpleTestCase):
    def test_small_value_is_returned_as_is(self):
        value = {"messages": [1, 2, 3, 4, 5]}

        with _config():
            self.assertIs(trim_for_details(value), value)

    def test_threshold_counts_characters_of_keys_and_values(self):
        # key 3 字符 + value 997 字符 = 1000,不超过阈值
        at_limit = {"abc": "x" * 997}
        over_limit = {"abc": "x" * 998}

        with _config(WORKFLOW_DETAILS_MAX_STR_LENGTH=10):
            self.assertIs(trim_for_details(at_limit), at_limit)
            self.assertEqual(trim_for_details(over_limit), {"abc": "x" * 10 + "…<省略 988 字>"})

    def test_estimate_stops_once_threshold_is_exceeded(self):
        class Exploding:
            def __str__(self):
                raise AssertionError("超过阈值后不应继续估算")

        value = ["y" * 2000, Exploding()]

        with _config():
            # 第一项已超过阈值,不会再去估算第二项;精简时第二项在保留范围内原样返回
            trimmed = trim_for_details(value)

        self.assertEqual(trimmed[0], "y" * 50 + "…<省略 1950 字>")

    def test_default_threshold_is_500_characters(self):
        with patch("application.workflow.execution_details.CONFIG.get", side_effect=lambda key, default: default):
            self.assertEqual(trim_for_details("z" * 500), "z" * 500)
            self.assertEqual(trim_for_details("z" * 501), "z" * 500 + "…<省略 1 字>")

    def test_scalars_are_returned_as_is(self):
        with _config():
            for value in (None, True, 3, 1.5):
                self.assertIs(trim_for_details(value), value)

    def test_nested_long_list_keeps_tail_with_placeholder(self):
        value = {"tools": [{"name": "run_command"}], "messages": _messages(8, 200)}

        with _config(WORKFLOW_DETAILS_MAX_STR_LENGTH=1000):
            trimmed = trim_for_details(value)

        self.assertEqual(trimmed["tools"], [{"name": "run_command"}])
        self.assertEqual(trimmed["messages"][0], "<省略前 5 项>")
        self.assertEqual(trimmed["messages"][1:], value["messages"][5:])
        # 原值不被修改
        self.assertEqual(len(value["messages"]), 8)

    def test_long_strings_are_truncated_at_any_depth(self):
        value = [{"content": "a" * 3000}]

        with _config():
            trimmed = trim_for_details(value)

        self.assertEqual(trimmed[0]["content"], "a" * 50 + "…<省略 2950 字>")
        self.assertEqual(len(value[0]["content"]), 3000)

    def test_top_level_long_string(self):
        with _config():
            self.assertEqual(trim_for_details("b" * 2000), "b" * 50 + "…<省略 1950 字>")

    def test_tuple_is_trimmed_as_list(self):
        with _config():
            trimmed = trim_for_details(tuple("c" * 300 for _ in range(5)))

        self.assertEqual(trimmed[0], "<省略前 2 项>")
        self.assertEqual(len(trimmed), 4)

    def test_invalid_config_falls_back_to_default(self):
        value = _messages(15, 2000)

        with _config(WORKFLOW_DETAILS_MAX_LIST_ITEMS="abc", WORKFLOW_DETAILS_MAX_STR_LENGTH=0):
            trimmed = trim_for_details(value)

        # 默认保留 10 项、字符串 500 字
        self.assertEqual(trimmed[0], "<省略前 5 项>")
        self.assertEqual(len(trimmed), 11)
        self.assertTrue(trimmed[1]["content"].endswith("…<省略 1502 字>"))


class NodeDetailsTrimTests(SimpleTestCase):
    def test_tool_lib_node_trims_params_and_result(self):
        node = ToolLibNode.__new__(ToolLibNode)
        messages = _messages(8)
        node.data = {"params": {"tools": [], "messages": messages}}
        node.get_context = MagicMock(return_value=messages + [{"type": "AI", "content": "done"}])

        with _config():
            details = _details(node)

        self.assertEqual(details["params"]["messages"][0], "<省略前 5 项>")
        self.assertEqual(details["result"][0], "<省略前 6 项>")
        self.assertEqual(details["result"][-1], {"type": "AI", "content": "done"})
        self.assertEqual(len(node.data["params"]["messages"]), 8)

    def test_variable_assign_trims_values_but_keeps_types(self):
        node = VariableAssignNode.__new__(VariableAssignNode)
        node.status = None
        full = _messages(8)
        node.data = {
            "variable_list": [],
            "result_list": [
                {
                    "name": "上下文数据",
                    "input_value": full,
                    "input_type": "list",
                    "output_value": full + [{"type": "AI", "content": "ok"}],
                    "output_type": "list",
                },
                {"name": "x", "input_value": "a", "input_type": "str", "output_value": "b", "output_type": "str"},
            ],
        }

        with _config():
            details = _details(node)

        trimmed, untouched = details["result_list"]
        self.assertEqual(trimmed["input_value"][0], "<省略前 5 项>")
        self.assertEqual(trimmed["output_value"][0], "<省略前 6 项>")
        self.assertEqual((trimmed["input_type"], trimmed["output_type"]), ("list", "list"))
        self.assertEqual(untouched["output_value"], "b")
        # data 中保留完整值
        self.assertEqual(len(node.data["result_list"][0]["input_value"]), 8)
