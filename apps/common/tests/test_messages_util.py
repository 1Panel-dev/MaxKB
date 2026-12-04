import json

from django.test import SimpleTestCase
from langchain_core.messages import AIMessage, ToolMessage

from common.utils.messages_util import filter_tool_messages, to_ai_message_list


class ToAiMessageListTests(SimpleTestCase):
    def test_adjacent_text_blocks_are_merged_with_blank_line(self):
        result = to_ai_message_list(
            [
                {"type": "TEXT", "content": "呼呼呼呼呼"},
                {"type": "HTML", "content": "<b>html</b>"},
                {"type": "TEXT", "content": "请问你是在说我傻吗？"},
            ]
        )
        self.assertEqual(len(result), 1)
        self.assertIsInstance(result[0], AIMessage)
        self.assertEqual(result[0].content, "呼呼呼呼呼\n\n<b>html</b>\n\n请问你是在说我傻吗？")

    def test_empty_and_non_history_blocks_do_not_break_merge(self):
        result = to_ai_message_list(
            [
                {"type": "TEXT", "content": "a"},
                {"type": "TEXT", "content": ""},
                {"type": "REASONING", "content": "thinking"},
                {"type": "TEXT", "content": "b"},
            ]
        )
        self.assertEqual([m.content for m in result], ["a\n\nb"])

    def test_tool_block_breaks_merge(self):
        result = to_ai_message_list(
            [
                {"type": "TEXT", "content": "before"},
                {
                    "type": "TOOL",
                    "id": "call-1",
                    "content": "search",
                    "arguments": json.dumps({"q": "x"}),
                    "result": "found",
                },
                {"type": "TEXT", "content": "after 1"},
                {"type": "TEXT", "content": "after 2"},
            ]
        )
        self.assertEqual([type(m) for m in result], [AIMessage, AIMessage, ToolMessage, AIMessage])
        self.assertEqual(result[0].content, "before")
        self.assertEqual(result[1].tool_calls[0]["name"], "search")
        self.assertEqual(result[1].content, "")
        self.assertEqual(result[2].tool_call_id, "call-1")
        self.assertEqual(result[3].content, "after 1\n\nafter 2")

    def test_no_content_returns_fallback_message(self):
        result = to_ai_message_list([{"type": "TEXT", "content": ""}])
        self.assertEqual(len(result), 1)
        self.assertIsInstance(result[0], AIMessage)
        self.assertTrue(result[0].content)


class FilterToolMessagesTests(SimpleTestCase):
    def test_keeps_only_upload_tool_calls_in_order(self):
        upload_a = {"type": "TOOL", "id": "a", "name": "upload", "arguments": "{}", "content": "ok"}
        upload_b = {"type": "TOOL", "id": "b", "name": "upload", "arguments": "{}", "content": "ok"}
        messages = [
            {"type": "TEXT", "content": "upload"},
            upload_a,
            {"type": "TOOL", "id": "c", "name": "search", "arguments": "{}", "content": ""},
            "not a dict",
            upload_b,
        ]
        self.assertEqual(filter_tool_messages(messages), [upload_a, upload_b])

    def test_custom_name_and_empty_messages(self):
        search = {"type": "TOOL", "name": "search"}
        self.assertEqual(filter_tool_messages([search], "search"), [search])
        self.assertEqual(filter_tool_messages(None), [])
