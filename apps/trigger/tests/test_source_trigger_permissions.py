import json
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from rest_framework.exceptions import ValidationError

from application.models import Application
from common.auth.constants.permission_constants import PermissionConstants
from common.exception.app_exception import AppUnauthorizedFailed, BadRequest400, NotFound404
from tools.models import Tool
from trigger.models import Trigger, TriggerTask
from trigger.views.trigger import TaskSourceTriggerView


class SourceTriggerPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.app = Application.objects.create(name="Application")
        cls.tool = Tool.objects.create(name="Tool")
        cls.trigger = Trigger.objects.create(name="Event", trigger_type="EVENT", trigger_setting={"token": "test-only"})
        cls.task = TriggerTask.objects.create(trigger=cls.trigger, source_type="APPLICATION", source_id=cls.app.pk)

    def setUp(self):
        self.enterContext(patch("common.log.log.Log"))
        self.deploy = self.enterContext(patch("trigger.handler.simple_tools.deploy"))
        self.undeploy = self.enterContext(patch("trigger.handler.simple_tools.undeploy"))
        self.request = SimpleNamespace(
            auth=SimpleNamespace(roles={"USER:w:default"}, permissions={}),
            user=SimpleNamespace(id=uuid4(), type="test"),
            path="/",
            META={},
            query_params={},
            data={},
        )
        self.scope = {"source_id": str(self.app.pk), "source_type": "APPLICATION", "workspace_id": "default"}
        self.detail = {**self.scope, "trigger_id": str(self.trigger.pk)}

    def grant(self, action, *, kind="APPLICATION", source=None, workspace="default"):
        constant = PermissionConstants[f"{kind}_TRIGGER_{action}"]
        factory = (
            constant.get_workspace_application_permission()
            if kind == "APPLICATION"
            else constant.get_workspace_tool_permission()
        )
        permission = factory(None, {f"{kind.lower()}_id": str(source or self.app.pk), "workspace_id": workspace})
        key = permission.get_resource_permission_key(permission.resource_id)
        self.request.auth.permissions[key] = self.request.auth.permissions.get(key, 0) | permission.bit()

    def test_membership_or_unrelated_grants_do_not_authorize_any_source_operation(self):
        self.grant("READ", source=uuid4())
        self.grant("READ", workspace="another")
        for view, method, scope in (
            (TaskSourceTriggerView, "get", self.scope),
            (TaskSourceTriggerView, "post", self.scope),
            (TaskSourceTriggerView.Operate, "get", self.detail),
            (TaskSourceTriggerView.Operate, "put", self.detail),
            (TaskSourceTriggerView.Operate, "delete", self.detail),
        ):
            with self.subTest(method=method, view=view), self.assertRaises(AppUnauthorizedFailed):
                getattr(view(), method)(self.request, **scope)

    def test_dedicated_read_grant_returns_linked_trigger_but_cannot_edit(self):
        self.grant("READ")
        response = TaskSourceTriggerView().get(self.request, **self.scope)
        rows = json.loads(response.content)["data"]
        self.assertEqual([row["id"] for row in rows], [str(self.trigger.pk)])
        self.assertEqual(rows[0]["trigger_setting"]["token"], "")
        response = TaskSourceTriggerView.Operate().get(self.request, **self.detail)
        detail = json.loads(response.content)["data"]
        self.assertEqual(detail["trigger_task"]["id"], str(self.task.pk))
        self.assertEqual(detail["trigger_setting"]["token"], "")
        with self.assertRaises(AppUnauthorizedFailed):
            TaskSourceTriggerView.Operate().put(self.request, **self.detail)

    def test_manager_still_needs_matching_workspace_source_and_trigger(self):
        self.request.auth.roles.update({"WORKSPACE_MANAGE:w:default", "WORKSPACE_MANAGE:w:another"})
        for scope in (
            {**self.detail, "source_type": "TOOL", "source_id": str(self.tool.pk)},
            {**self.detail, "workspace_id": "another"},
            {**self.detail, "trigger_id": str(uuid4())},
        ):
            for method in ("get", "put", "delete"):
                with self.subTest(scope=scope, method=method), self.assertRaises(NotFound404):
                    getattr(TaskSourceTriggerView.Operate(), method)(self.request, **scope)
        with self.assertRaises(BadRequest400):
            TaskSourceTriggerView().get(self.request, **{**self.scope, "source_type": "unknown"})
        self.assertTrue(TriggerTask.objects.filter(pk=self.task.pk).exists())
        self.undeploy.assert_not_called()

    def test_workspace_manager_and_workspace_wide_read_grant_can_read_linked_trigger(self):
        self.request.auth.roles = {"WORKSPACE_MANAGE:w:default"}
        detail = TaskSourceTriggerView.Operate().get(self.request, **self.detail)
        self.assertEqual(json.loads(detail.content)["data"]["trigger_setting"]["token"], "test-only")
        listing = TaskSourceTriggerView().get(self.request, **self.scope)
        self.assertEqual(json.loads(listing.content)["data"][0]["trigger_setting"]["token"], "")
        self.request.auth.roles.clear()
        permission = PermissionConstants.APPLICATION_TRIGGER_READ.get_workspace_permission_workspace_manage_role()(
            None, self.scope
        )
        self.request.auth.permissions[permission.get_resource_permission_key(None)] = permission.bit()
        self.assertEqual(TaskSourceTriggerView.Operate().get(self.request, **self.detail).status_code, 200)

    def test_shared_webhook_requires_grants_on_every_task_source(self):
        TriggerTask.objects.create(trigger=self.trigger, source_type="TOOL", source_id=self.tool.pk)
        self.grant("READ")
        self.grant("EDIT")
        self.assertEqual(json.loads(TaskSourceTriggerView().get(self.request, **self.scope).content)["data"], [])
        with self.assertRaises(NotFound404):
            TaskSourceTriggerView.Operate().get(self.request, **self.detail)
        self.request.data = {"name": "Changed", "trigger_task": [{"meta": {"checked": True}}]}
        with self.assertRaises(NotFound404):
            TaskSourceTriggerView.Operate().put(self.request, **self.detail)
        self.trigger.refresh_from_db()
        self.assertEqual(self.trigger.name, "Event")
        self.grant("READ", kind="TOOL", source=self.tool.pk)
        detail = TaskSourceTriggerView.Operate().get(self.request, **self.detail)
        self.assertEqual(json.loads(detail.content)["data"]["trigger_setting"]["token"], "")
        with self.assertRaises(NotFound404):
            TaskSourceTriggerView.Operate().put(self.request, **self.detail)
        self.grant("EDIT", kind="TOOL", source=self.tool.pk)
        edited = TaskSourceTriggerView.Operate().put(self.request, **self.detail)
        self.assertEqual(json.loads(edited.content)["data"]["trigger_task"]["meta"], {"checked": True})
        self.assertEqual(json.loads(edited.content)["data"]["trigger_setting"]["token"], "test-only")

    def test_legacy_foreign_task_is_not_authorized_by_workspace_manager_role(self):
        foreign = Tool.objects.create(name="Other", workspace_id="another")
        TriggerTask.objects.create(trigger=self.trigger, source_type="TOOL", source_id=foreign.pk)
        self.request.auth.roles.add("WORKSPACE_MANAGE:w:default")
        with self.assertRaises(NotFound404):
            TaskSourceTriggerView.Operate().get(self.request, **self.detail)

    def test_removing_one_source_does_not_undeploy_the_remaining_tasks(self):
        other = TriggerTask.objects.create(trigger=self.trigger, source_type="TOOL", source_id=self.tool.pk)
        self.grant("DELETE")
        TaskSourceTriggerView.Operate().delete(self.request, **self.detail)
        self.assertFalse(TriggerTask.objects.filter(pk=self.task.pk).exists())
        self.assertTrue(TriggerTask.objects.filter(pk=other.pk).exists())
        self.undeploy.assert_not_called()
        self.grant("DELETE", kind="TOOL", source=self.tool.pk)
        TaskSourceTriggerView.Operate().delete(
            self.request, **{**self.detail, "source_type": "TOOL", "source_id": str(self.tool.pk)}
        )
        self.assertFalse(Trigger.objects.filter(pk=self.trigger.pk).exists())
        self.undeploy.assert_called_once()

    def test_detaching_a_scheduled_task_refreshes_the_schedule_for_remaining_tasks(self):
        self.trigger.trigger_type = "SCHEDULED"
        self.trigger.save(update_fields=["trigger_type"])
        remaining = TriggerTask.objects.create(trigger=self.trigger, source_type="TOOL", source_id=self.tool.pk)
        self.grant("DELETE")

        TaskSourceTriggerView.Operate().delete(self.request, **self.detail)

        self.assertEqual(list(self.trigger.triggertask_set.values_list("pk", flat=True)), [remaining.pk])
        self.deploy.assert_called_once()
        self.undeploy.assert_not_called()

    def test_create_accepts_only_one_task_for_the_authorized_source(self):
        self.grant("CREATE", kind="TOOL", source=self.tool.pk)
        scope = {**self.scope, "source_type": "TOOL", "source_id": str(self.tool.pk)}
        trigger_id = str(uuid4())
        self.request.data = {
            "id": trigger_id,
            "name": "New",
            "trigger_type": "EVENT",
            "trigger_setting": {"token": "test-only"},
        }
        task = {"source_type": "TOOL", "source_id": str(self.tool.pk)}
        for invalid in (
            [],
            [task, task],
            [{**task, "source_id": str(uuid4())}],
            [{**task, "source_type": "APPLICATION"}],
        ):
            self.request.data["trigger_task"] = invalid
            with self.subTest(tasks=invalid), self.assertRaises(ValidationError):
                TaskSourceTriggerView().post(self.request, **scope)
        self.assertFalse(Trigger.objects.filter(pk=trigger_id).exists())
        self.deploy.assert_not_called()
        self.request.data["trigger_task"] = [task]
        TaskSourceTriggerView().post(self.request, **scope)
        self.assertTrue(
            TriggerTask.objects.filter(trigger_id=trigger_id, source_id=self.tool.pk, source_type="TOOL").exists()
        )
        self.deploy.assert_called_once()
