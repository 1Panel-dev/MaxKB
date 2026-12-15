# coding=utf-8

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.models import Application
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.db.search import page_search


def on_portal_applications():
    """门户当前可展示的已上架应用。"""
    return Application.objects.filter(is_publish=True, is_portal=True)


def linked_on_portal_applications(category_id=None, *, application_ids=None):
    """关联到分类、且当前真实上架在门户的应用。"""
    queryset = on_portal_applications()
    if category_id is not None:
        queryset = queryset.filter(portal_category_relations__category_id=category_id)
    if application_ids is not None:
        queryset = queryset.filter(id__in=application_ids)
    return queryset.distinct()


def _get_workspace_name_mapping(workspace_ids):
    workspace_model = DatabaseModelManage.get_model("workspace_model")
    if workspace_model is None or not workspace_ids:
        return {}
    return {
        str(workspace.id): workspace.name
        for workspace in workspace_model.objects.filter(id__in=workspace_ids).only("id", "name")
    }


def _serialize_portal_application(application):
    return {
        "id": str(application.id),
        "name": application.name,
        "desc": application.desc,
        "workspace_id": application.workspace_id,
        "workspace_name": application.workspace_id,
        "nick_name": application.user.nick_name if application.user is not None else "",
        "create_time": str(application.create_time),
    }


def page_portal_application_queryset(queryset, current_page, page_size):
    queryset = queryset.select_related("user").order_by("-create_time", "id")
    page = page_search(current_page, page_size, queryset, _serialize_portal_application)
    workspace_name_mapping = _get_workspace_name_mapping({record["workspace_id"] for record in page["records"]})
    for record in page["records"]:
        record["workspace_name"] = workspace_name_mapping.get(record["workspace_id"], record["workspace_id"])
    return page


class PortalApplicationQuerySerializer(serializers.Serializer):
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        label=_("Application Name"),
        help_text=_("Application name"),
    )

    def page(self, current_page, page_size, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        queryset = on_portal_applications()
        name = (self.validated_data.get("name") or "").strip()
        if name:
            queryset = queryset.filter(name__icontains=name)
        return page_portal_application_queryset(queryset, current_page, page_size)
