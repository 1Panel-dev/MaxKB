# coding=utf-8
"""
@project: MaxKB
@Author：niu
@file： task_source_trigger.py
@date：2026/1/22 16:18
@desc:
"""

from typing import Dict

from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.models import Application
from common.exception.app_exception import NotFound404
from tools.models import Tool
from trigger.models import TriggerTypeChoices, Trigger, TriggerTaskTypeChoices
from trigger.permissions import source_trigger_permission
from trigger.serializers.trigger import (
    TriggerModelSerializer,
    TriggerSerializer,
    ApplicationTriggerTaskSerializer,
    ToolTriggerTaskSerializer,
    TriggerTaskModelSerializer,
)


class TaskSourceTriggerTaskEditRequest(serializers.Serializer):
    meta = serializers.DictField(default=dict, required=False)
    parameter = serializers.DictField(default=dict, required=False)


class TaskSourceTriggerEditRequest(serializers.Serializer):
    name = serializers.CharField(required=False, label=_("trigger name"))
    desc = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("trigger description"))
    trigger_type = serializers.ChoiceField(required=False, choices=TriggerTypeChoices)
    trigger_setting = serializers.DictField(required=False, label=_("trigger setting"))
    meta = serializers.DictField(default=dict, required=False)
    trigger_task = TaskSourceTriggerTaskEditRequest(many=True, required=False)


_SOURCE_MODELS = {TriggerTaskTypeChoices.APPLICATION: Application, TriggerTaskTypeChoices.TOOL: Tool}


class SourceTriggerResponse(serializers.ModelSerializer):
    trigger_setting = serializers.SerializerMethodField()

    class Meta:
        model = Trigger
        fields = (
            "id",
            "workspace_id",
            "name",
            "desc",
            "trigger_type",
            "trigger_setting",
            "meta",
            "is_active",
            "user",
            "create_time",
            "update_time",
        )

    def get_trigger_setting(self, trigger):
        setting = trigger.trigger_setting
        if "token" in setting and not self.context.get("show_webhook_token"):
            return {**setting, "token": ""}
        return setting


class TaskSourceScope(serializers.Serializer):
    workspace_id = serializers.CharField(required=True, label=_("workspace id"))
    source_type = serializers.ChoiceField(choices=TriggerTaskTypeChoices, label=_("source type"))
    source_id = serializers.UUIDField(required=True, label=_("source id"))

    def validate(self, attrs):
        model = _SOURCE_MODELS[attrs["source_type"]]
        self.source = model.objects.filter(pk=attrs["source_id"], workspace_id=attrs["workspace_id"]).first()
        if self.source is None:
            raise NotFound404(404, _("Resource does not exist"))
        return attrs

    def scoped_triggers(self):
        return Trigger.objects.filter(
            workspace_id=self.validated_data["workspace_id"],
            triggertask__source_type=self.validated_data["source_type"],
            triggertask__source_id=self.source.pk,
        )

    def has_source_permission(self, action, source_type, source_id):
        request = self.context["request"]
        scope = {
            "workspace_id": self.validated_data["workspace_id"],
            "source_type": source_type,
            "source_id": str(source_id),
        }
        resolve = source_trigger_permission(action, system=self.context.get("system", False))
        return resolve(request, scope).hasPermission(request, **scope)

    def authorized_triggers(self, queryset, action):
        # A trigger's setting and webhook token apply to every task attached to it.
        triggers = list(queryset.prefetch_related("triggertask_set"))
        route_source = (self.validated_data["source_type"], self.source.pk)
        sources_by_trigger = {
            trigger.pk: {(task.source_type, task.source_id) for task in trigger.triggertask_set.all()}
            for trigger in triggers
        }
        allowed = {route_source}  # Checked by the view and validate().
        workspace_id = self.validated_data["workspace_id"]
        permitted_ids = {kind: set() for kind in _SOURCE_MODELS}
        for kind, source_id in set().union(*sources_by_trigger.values()) - allowed:
            if kind not in _SOURCE_MODELS:
                continue
            if self.has_source_permission(action, kind, source_id):
                permitted_ids[kind].add(source_id)
        for kind, ids in permitted_ids.items():
            if ids:
                in_workspace = _SOURCE_MODELS[kind].objects.filter(workspace_id=workspace_id, pk__in=ids)
                allowed.update((kind, pk) for pk in in_workspace.values_list("pk", flat=True))
        return [
            trigger
            for trigger in triggers
            if route_source in sources_by_trigger[trigger.pk] and sources_by_trigger[trigger.pk] <= allowed
        ]


class TaskSourceTriggerSerializer(TaskSourceScope):
    user_id = serializers.UUIDField(required=True, label=_("User ID"))

    def insert(self, instance, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        tasks = instance.get("trigger_task")
        if not isinstance(tasks, list) or len(tasks) != 1:
            raise serializers.ValidationError(_("Trigger task number must be one"))
        task = tasks[0]
        if not isinstance(task, dict) or task.get("source_type") != self.validated_data["source_type"]:
            raise serializers.ValidationError(_("Incorrect trigger task"))
        if serializers.UUIDField().run_validation(task.get("source_id")) != self.validated_data["source_id"]:
            raise serializers.ValidationError(_("Incorrect trigger task"))
        return TriggerSerializer(data=self.data).insert(instance)


class TaskSourceTriggerOperateSerializer(TaskSourceScope):
    trigger_id = serializers.UUIDField(required=True, label=_("trigger id"))

    def get_trigger(self, action, *, lock=False):
        queryset = self.scoped_triggers().filter(pk=self.validated_data["trigger_id"])
        if lock:
            queryset = queryset.select_for_update(of=("self",))
        triggers = self.authorized_triggers(queryset, action)
        if not triggers:
            raise NotFound404(404, _("Trigger not found"))
        return triggers[0]

    def source_task(self, trigger):
        return next(
            task
            for task in trigger.triggertask_set.all()
            if task.source_type == self.validated_data["source_type"] and task.source_id == self.source.pk
        )

    def detail(self, trigger):
        source_type = self.validated_data["source_type"]
        task = self.source_task(trigger)
        if source_type == TriggerTaskTypeChoices.APPLICATION:
            source_data = {"application_task": ApplicationTriggerTaskSerializer(self.source).data}
        else:
            source_data = {"tool_task": ToolTriggerTaskSerializer(self.source).data}
        show_token = "token" in trigger.trigger_setting and all(
            self.has_source_permission("EDIT", task.source_type, task.source_id)
            for task in trigger.triggertask_set.all()
        )
        return {
            **SourceTriggerResponse(trigger, context={"show_webhook_token": show_token}).data,
            "trigger_task": TriggerTaskModelSerializer(task).data,
            **source_data,
        }

    def one(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        return self.detail(self.get_trigger("READ"))

    @transaction.atomic
    def edit(self, instance: Dict, with_valid=True):
        from trigger.handler.simple_tools import deploy, undeploy

        if with_valid:
            self.is_valid(raise_exception=True)
        trigger = self.get_trigger("EDIT", lock=True)
        serializer = TaskSourceTriggerEditRequest(data=instance)
        serializer.is_valid(raise_exception=True)
        valid_data = serializer.validated_data

        for field in ("name", "desc", "trigger_type", "trigger_setting", "meta"):
            if field in valid_data:
                setattr(trigger, field, valid_data[field])
        trigger.save()

        tasks = valid_data.get("trigger_task")
        if tasks is not None:
            if len(tasks) != 1:
                raise serializers.ValidationError(_("Trigger task number must be one"))
            task = self.source_task(trigger)
            task.parameter = tasks[0]["parameter"]
            task.meta = tasks[0]["meta"]
            task.save(update_fields=["parameter", "meta"])

        if "trigger_type" in valid_data or "trigger_setting" in valid_data:
            if trigger.is_active and trigger.trigger_type == TriggerTypeChoices.SCHEDULED:
                deploy(TriggerModelSerializer(trigger).data)
            else:
                undeploy(TriggerModelSerializer(trigger).data)
        return self.detail(trigger)

    @transaction.atomic
    def delete(self):
        from trigger.handler.simple_tools import deploy, undeploy

        self.is_valid(raise_exception=True)
        trigger = (
            self.scoped_triggers().select_for_update(of=("self",)).filter(pk=self.validated_data["trigger_id"]).first()
        )
        if trigger is None:
            raise NotFound404(404, _("Trigger not found"))
        deleted, _counts = trigger.triggertask_set.filter(
            source_id=self.source.pk, source_type=self.validated_data["source_type"]
        ).delete()
        if not deleted:
            raise NotFound404(404, _("Task not found"))
        if not trigger.triggertask_set.exists():
            undeploy(TriggerModelSerializer(trigger).data)
            trigger.delete()
        elif trigger.is_active and trigger.trigger_type == TriggerTypeChoices.SCHEDULED:
            deploy(TriggerModelSerializer(trigger).data)
        return True


class TaskSourceTriggerListSerializer(TaskSourceScope):
    def list(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        triggers = self.authorized_triggers(self.scoped_triggers().filter(is_active=True), "READ")
        return SourceTriggerResponse(triggers, many=True).data
