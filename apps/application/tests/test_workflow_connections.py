from unittest.mock import Mock, patch

from django.db import connection, connections, transaction
from django.test import SimpleTestCase

from application.workflow.common import AsyncRunner, WorkflowType
from application.workflow.workflow_manage import WorkflowManage
from common.utils.thread_pool import release_connection_before_wait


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
