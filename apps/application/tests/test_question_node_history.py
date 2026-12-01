from django.test import SimpleTestCase

from application.models import ChatRecord
from application.workflow.nodes.question_node.question_node import _get_history_message

NODE_ID = "question-node-1"


def _record(problem, answer, node_question, node_answer):
    return ChatRecord(
        problem_text=problem,
        answer_text=answer,
        question={"content": problem},
        messages=[{"type": "TEXT", "content": answer}],
        details=[
            {"node_id": "start-node", "type": "start-node"},
            {"node_id": NODE_ID, "type": "question-node", "question": node_question, "answer": node_answer},
        ],
    )


class QuestionNodeHistoryTests(SimpleTestCase):
    def setUp(self):
        self.records = [
            _record("q1", "final answer 1", "prompt 1", "optimized 1"),
            _record("q2", "final answer 2", "prompt 2", "optimized 2"),
        ]

    def _contents(self, messages):
        return [(m.type, m.content) for m in messages]

    def test_node_type_uses_own_question_and_answer(self):
        messages = _get_history_message(self.records, 1, "NODE", NODE_ID)
        self.assertEqual(self._contents(messages), [("human", "prompt 2"), ("ai", "optimized 2")])

    def test_workflow_type_uses_chat_record_messages(self):
        messages = _get_history_message(self.records, 2, "WORKFLOW", NODE_ID)
        self.assertEqual(
            self._contents(messages),
            [("human", "q1"), ("ai", "final answer 1"), ("human", "q2"), ("ai", "final answer 2")],
        )

    def test_node_type_skips_rounds_where_node_did_not_run(self):
        self.records[0].details = [{"node_id": "start-node", "type": "start-node"}]
        messages = _get_history_message(self.records, 2, "NODE", NODE_ID)
        self.assertEqual(self._contents(messages), [("human", "prompt 2"), ("ai", "optimized 2")])

    def test_zero_dialogue_number_returns_empty(self):
        self.assertEqual(_get_history_message(self.records, 0, "NODE", NODE_ID), [])
