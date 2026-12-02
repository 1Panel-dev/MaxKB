from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.test import SimpleTestCase

from common.utils.shared_resource_auth import filter_authorized_ids


class WorkflowKnowledgeScopeTests(SimpleTestCase):
    def test_database_uuids_and_saved_strings_use_the_same_workspace_filter(self):
        local, shared, denied = uuid4(), uuid4(), uuid4()
        with (
            patch("common.utils.shared_resource_auth.QuerySet") as query,
            patch("common.utils.shared_resource_auth.DatabaseModelManage.get_model") as get_handler,
        ):
            query.return_value.filter.return_value.values_list.return_value = [local]
            handler = get_handler.return_value
            handler.return_value = [MagicMock(id=shared)]
            result = filter_authorized_ids("knowledge", [shared, str(denied), local], "workspace")

        self.assertEqual(result, [str(shared), str(local)])
        query.return_value.filter.assert_called_with(id__in=[str(shared), str(denied)])
        handler.assert_called_once_with(query.return_value.filter.return_value, "workspace")
