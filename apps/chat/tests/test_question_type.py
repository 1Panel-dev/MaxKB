from types import SimpleNamespace

from django.test import SimpleTestCase

from chat.serializers.chat import ChatSerializers


class QuestionTypeTests(SimpleTestCase):
    def get_question(self, question):
        serializer = SimpleNamespace(data={"chat_id": "c"})
        return ChatSerializers.get_defaults_record(serializer, question)["question"]

    def test_adds_type_for_entries_without_it(self):
        message = {"content": "hi", "image_list": [{"file_id": "f"}]}
        self.assertEqual(self.get_question(message), {**message, "type": "QUESTION"})
        # 不修改调用方传入的 message
        self.assertNotIn("type", message)

    def test_wraps_plain_text(self):
        self.assertEqual(self.get_question("hi"), {"content": "hi", "type": "QUESTION"})
