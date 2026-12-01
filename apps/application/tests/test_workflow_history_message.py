from django.test import SimpleTestCase

from application.models import ChatRecord
from application.workflow.history_message import get_history_message, media_detail_url

NODE_ID = "media-node-1"
IMAGE_MEDIA = {"media_key": "image_list", "media_type": "image_url", "to_media_url": media_detail_url}
VIDEO_MEDIA = {"media_key": "video_list", "media_type": "video_url", "to_media_url": media_detail_url}


def _record(problem, answer, node_details):
    return ChatRecord(
        problem_text=problem,
        answer_text=answer,
        question={"content": problem},
        messages=[{"type": "TEXT", "content": answer}],
        details=[{"node_id": "start-node", "type": "start-node"}, {"node_id": NODE_ID, **node_details}],
    )


def _contents(messages):
    return [(m.type, m.content) for m in messages]


class WorkflowHistoryMessageTests(SimpleTestCase):
    def setUp(self):
        self.records = [
            _record(
                "q1",
                "final answer 1",
                {"question": "prompt 1", "answer": "described 1", "image_list": [{"file_id": "f1"}]},
            ),
            _record(
                "q2",
                "final answer 2",
                {"question": "prompt 2", "answer": "described 2", "image_list": [{"url": "http://img/2.png"}]},
            ),
        ]

    def test_node_type_uses_own_question_images_and_answer(self):
        messages = get_history_message(self.records, 2, "NODE", NODE_ID, **IMAGE_MEDIA)
        self.assertEqual(
            _contents(messages),
            [
                (
                    "human",
                    [
                        {"type": "text", "text": "prompt 1"},
                        {"type": "image_url", "image_url": {"url": "./oss/file/f1"}},
                    ],
                ),
                ("ai", "described 1"),
                (
                    "human",
                    [
                        {"type": "text", "text": "prompt 2"},
                        {"type": "image_url", "image_url": {"url": "http://img/2.png"}},
                    ],
                ),
                ("ai", "described 2"),
            ],
        )

    def test_node_type_with_video_media(self):
        self.records[1].details[1]["video_list"] = [{"file_id": "v2"}]
        messages = get_history_message(self.records, 1, "NODE", NODE_ID, **VIDEO_MEDIA)
        self.assertEqual(
            _contents(messages),
            [
                (
                    "human",
                    [
                        {"type": "text", "text": "prompt 2"},
                        {"type": "video_url", "video_url": {"url": "./oss/file/v2"}},
                    ],
                ),
                ("ai", "described 2"),
            ],
        )

    def test_node_type_without_media_uses_plain_question(self):
        """生成类节点不传媒体参数;理解类节点该轮没有图片时同样退化为纯文本"""
        self.assertEqual(
            _contents(get_history_message(self.records, 1, "NODE", NODE_ID)),
            [("human", "prompt 2"), ("ai", "described 2")],
        )
        self.records[1].details[1]["image_list"] = []
        self.assertEqual(
            _contents(get_history_message(self.records, 1, "NODE", NODE_ID, **IMAGE_MEDIA)),
            [("human", "prompt 2"), ("ai", "described 2")],
        )

    def test_workflow_type_uses_chat_record_messages(self):
        messages = get_history_message(self.records, 2, "WORKFLOW", NODE_ID, **IMAGE_MEDIA)
        self.assertEqual(
            _contents(messages),
            [("human", "q1"), ("ai", "final answer 1"), ("human", "q2"), ("ai", "final answer 2")],
        )

    def test_node_type_skips_rounds_where_node_did_not_run(self):
        self.records[0].details = [{"node_id": "start-node", "type": "start-node"}]
        messages = get_history_message(self.records, 2, "NODE", NODE_ID)
        self.assertEqual(_contents(messages), [("human", "prompt 2"), ("ai", "described 2")])

    def test_zero_dialogue_number_returns_empty(self):
        self.assertEqual(get_history_message(self.records, 0, "NODE", NODE_ID), [])
        self.assertEqual(get_history_message(self.records, 0, "WORKFLOW", NODE_ID), [])
