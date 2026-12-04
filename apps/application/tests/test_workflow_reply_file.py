from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from application.workflow.content_type import ContentType
from application.workflow.message.aggregator.aggregation_manager import AggregationManager
from application.workflow.message.struct.file_content import FileContent
from application.workflow.nodes.reply_node.handle.impl.file_reply import to_file_id_list
from application.workflow.nodes.reply_node.reply_node import ReplyNode, get_reply_handle
from application.workflow.status import Status
from common.exception.app_exception import AppUnauthorizedFailed

FILE_A = "019a0000-0000-7000-8000-0000000000a1"
FILE_B = "019a0000-0000-7000-8000-0000000000b1"
WORKFLOW_PARAMS = {"root_user_id": "019a0000-0000-7000-8000-0000000000aa"}


def _reply_node(node_params, reference_value=None):
    node = ReplyNode.__new__(ReplyNode)
    node.data = {}
    node.context = {}
    node.workflow_manage = MagicMock()
    node.workflow_manage.get_reference_field.return_value = reference_value
    node.workflow_manage.generate_prompt.side_effect = lambda prompt: prompt
    node.get_parameters = lambda: node_params
    node.get_workflow_parameters = lambda: WORKFLOW_PARAMS
    node.get_node_id = lambda: "reply"
    node.get_node_name = lambda: "Reply"
    node.write_context = lambda key, value: node.context.__setitem__(key, value)
    return node


def _stored_file(file_id):
    return SimpleNamespace(id=file_id, file_name=f"{file_id[-2:]}.png", file_size=10)


class FileIdListTest(SimpleTestCase):
    def test_accepts_file_objects_urls_and_ids_in_order_without_duplicates(self):
        value = [{"file_id": FILE_A, "url": f"./oss/file/{FILE_A}"}, {"url": f"./oss/file/{FILE_B}"}, FILE_A]
        self.assertEqual(to_file_id_list(value), [FILE_A, FILE_B])

    def test_accepts_rendered_text(self):
        self.assertEqual(to_file_id_list(str([{"file_id": FILE_A}])), [FILE_A])
        self.assertEqual(to_file_id_list(f'["{FILE_A}", "{FILE_B}"]'), [FILE_A, FILE_B])
        self.assertEqual(to_file_id_list(f"{FILE_A}, ./oss/file/{FILE_B}"), [FILE_A, FILE_B])

    def test_empty_values(self):
        self.assertEqual(to_file_id_list(None), [])
        self.assertEqual(to_file_id_list(""), [])
        self.assertEqual(to_file_id_list([{"name": "no-id"}]), [])


class ReplyFileTest(SimpleTestCase):
    def test_unknown_content_type_falls_back_to_text(self):
        self.assertTrue(get_reply_handle("UNKNOWN").support("TEXT"))

    @patch("application.workflow.nodes.reply_node.handle.impl.file_reply.get_authorized_file")
    def test_file_reply_reads_metadata_from_authorized_files(self, get_authorized_file):
        get_authorized_file.side_effect = lambda file_id, params: _stored_file(file_id)
        node = _reply_node(
            {"reply_type": "referencing", "fields": ["image", "image"], "content_type": "FILE", "is_result": True},
            reference_value=[{"file_id": FILE_A, "url": f"./oss/file/{FILE_A}"}, {"file_id": FILE_B}],
        )
        node.execute()

        self.assertEqual(
            [call.args for call in get_authorized_file.call_args_list],
            [(FILE_A, WORKFLOW_PARAMS), (FILE_B, WORKFLOW_PARAMS)],
        )
        expected = [
            {"file_id": FILE_A, "name": "a1.png", "url": f"./oss/file/{FILE_A}", "size": 10},
            {"file_id": FILE_B, "name": "b1.png", "url": f"./oss/file/{FILE_B}", "size": 10},
        ]
        self.assertEqual(node.context["answer"], expected)
        (message,) = [call.args[0] for call in node.workflow_manage.write.call_args_list]
        self.assertIsInstance(message, FileContent)
        self.assertEqual(message.to_dict()["file_list"], expected)

    @patch("application.workflow.nodes.reply_node.handle.impl.file_reply.get_authorized_file")
    def test_file_reply_rejects_unauthorized_file(self, get_authorized_file):
        get_authorized_file.side_effect = AppUnauthorizedFailed(403, "No permission to access")
        node = _reply_node({"reply_type": "content", "content": FILE_A, "content_type": "FILE", "is_result": True})
        with self.assertRaises(AppUnauthorizedFailed):
            node.execute()
        node.workflow_manage.write.assert_not_called()

    @patch("application.workflow.nodes.reply_node.handle.impl.file_reply.get_authorized_file")
    def test_file_reply_hidden_when_not_result(self, get_authorized_file):
        get_authorized_file.side_effect = lambda file_id, params: _stored_file(file_id)
        node = _reply_node({"reply_type": "content", "content": FILE_A, "content_type": "FILE", "is_result": False})
        node.execute()
        self.assertEqual(len(node.context["answer"]), 1)
        node.workflow_manage.write.assert_not_called()

    def test_file_contents_aggregate_by_id(self):
        manager = AggregationManager()
        manager.aggregate(FileContent("1", [{"file_id": FILE_A, "name": "a.png"}], Status.RUNNING, None, None))
        manager.aggregate(
            FileContent(
                "1",
                [{"file_id": FILE_B, "name": "b.pdf"}, {"file_id": FILE_A, "name": "a2.png"}],
                Status.SUCCESS,
                None,
                None,
            )
        )
        (content,) = manager.get_contents()
        self.assertEqual(content["type"], ContentType.FILE.value)
        self.assertEqual(content["status"], Status.SUCCESS.value)
        self.assertEqual([file["name"] for file in content["file_list"]], ["a2.png", "b.pdf"])
