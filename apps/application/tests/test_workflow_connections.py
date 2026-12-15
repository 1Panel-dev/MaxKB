from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.db import connection, connections, transaction
from django.test import SimpleTestCase

from application.workflow.common import AsyncRunner, WorkflowType
from application.workflow.nodes.ai_chat_node import ai_chat_node
from application.workflow.nodes.mcp_node.mcp_node import McpNode
from application.workflow.workflow_manage import WorkflowManage
from chat.serializers.chat import ResumeSerializers
from common.utils.thread_pool import release_connection_before_wait
from knowledge.serializers import common as knowledge_common


class WorkflowConnectionTests(SimpleTestCase):
    # These read-only checks need real autocommit without wrapping or flushing the database.
    databases = {"default"}

    def setUp(self):
        self.addCleanup(connection.close)

    def query(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone()[0]

    def test_disconnected_thread_does_not_open_a_connection(self):
        connection.close()
        with patch.object(connections["default"], "connect") as connect:
            release_connection_before_wait()
        connect.assert_not_called()

    def test_preserves_atomic_and_manually_managed_transactions(self):
        with transaction.atomic():
            self.query()
            original = connection.connection
            release_connection_before_wait()
            self.assertIs(connection.connection, original)
            self.assertEqual(self.query(), 1)

        transaction.set_autocommit(False)
        try:
            self.query()
            original = connection.connection
            release_connection_before_wait()
            self.assertIs(connection.connection, original)
        finally:
            transaction.rollback()
            transaction.set_autocommit(True)

    def test_workflow_releases_caller_and_cleans_up_node_thread(self):
        node = Mock()
        node.node.id = "start"
        manager = WorkflowManage(None, {}, WorkflowType.APPLICATION, None, lambda *_: node)
        self.query()
        with patch.object(manager, "_run_async") as start:
            start.side_effect = lambda _: self.assertIsNone(connection.connection)
            manager.run()
        start.assert_called_once_with(node)

        workers = []

        def run():
            self.query()
            workers.append(connections["default"])

        node.run.side_effect = run
        thread = manager._run_async(node)
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(workers), 1)
        self.assertIsNone(workers[0].connection)
        self.assertEqual(self.query(), 1)

    def test_agent_wait_releases_callers_connection_even_on_failure(self):
        self.query()
        caller = connections["default"]

        async def invoke():
            self.assertIsNone(caller.connection)
            raise RuntimeError("agent failure")

        with self.assertRaisesRegex(RuntimeError, "agent failure"):
            AsyncRunner().run_async(invoke)
        self.assertEqual(self.query(), 1)

    def test_non_streaming_model_call_releases_connection(self):
        manager = Mock(workflow_type=WorkflowType.APPLICATION)
        manager.get_parameters.return_value = {"workspace_id": "default"}
        manager.generate_prompt.side_effect = lambda text: text
        params = {"stream": False, "model_id": "demo", "model_params_setting": {}, "prompt": "test"}
        node = ai_chat_node.AIChatNode(SimpleNamespace(id="ai", properties={}), manager, lambda _: params)

        def invoke(_):
            self.assertIsNone(connection.connection)
            raise RuntimeError("model failure")

        self.query()
        with (
            patch.object(ai_chat_node, "get_model_instance_by_model_workspace_id", return_value=Mock(invoke=invoke)),
            patch.object(ai_chat_node, "filter_authorized_ids", return_value=[]),
            patch.object(node, "_handle_mcp", return_value=False),
            self.assertRaisesRegex(RuntimeError, "model failure"),
        ):
            node._execute()
        self.assertEqual(self.query(), 1)

    def test_model_loading_does_not_hold_the_knowledge_query_connection(self):
        knowledge = object()

        def load_model(instance):
            self.assertIs(instance, knowledge)
            self.assertIsNone(connection.connection)
            return "model"

        self.query()
        with (
            patch.object(knowledge_common, "QuerySet") as queryset,
            patch.object(knowledge_common, "get_embedding_model_by_knowledge", load_model),
        ):
            queryset.return_value.select_related.return_value.filter.return_value.first.return_value = knowledge
            self.assertEqual(knowledge_common.get_embedding_model_by_knowledge_id("kb"), "model")
        self.assertEqual(self.query(), 1)

    def test_resume_stream_releases_request_connection_before_consuming(self):
        self.query()
        caller = connections["default"]
        observed = []

        def consume(**kwargs):
            observed.append(caller.connection)
            kwargs["on_done"]()

        stream = ResumeSerializers()._stream_from_queue(SimpleNamespace(consume=consume), "record", "0")
        self.assertEqual(list(stream), ["data: [DONE]\n\n"])
        self.assertEqual(observed, [None])
        self.assertEqual(self.query(), 1)

    def test_mcp_node_releases_connection_before_session_start(self):
        params = {"mcp_servers": {}, "mcp_server": "library", "mcp_tool": "retrieve"}
        node = McpNode(SimpleNamespace(id="mcp"), Mock(), lambda _: params)
        self.query()
        caller = connections["default"]

        def start_session(_):
            self.assertIsNone(caller.connection)
            raise RuntimeError("session failure")

        with (
            patch("application.workflow.nodes.mcp_node.mcp_node.ToolExecutor"),
            patch("application.workflow.nodes.mcp_node.mcp_node.create_mcp_client", start_session),
            self.assertRaisesRegex(RuntimeError, "session failure"),
        ):
            node.execute()
        self.assertEqual(self.query(), 1)
