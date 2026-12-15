# coding=utf-8

import uuid_utils.compat as uuid

from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from common.exception.app_exception import AppApiException
from portal.models import PortalCategory, PortalCategoryApplication
from portal.serializers.application import (
    linked_on_portal_applications,
    on_portal_applications,
    page_portal_application_queryset,
)

CATEGORY_APPLICATION_PAGE_SIZE = 20


def _to_uuid(value, message):
    try:
        return uuid.UUID(str(value))
    except (AttributeError, TypeError, ValueError) as exc:
        raise AppApiException(500, message) from exc


def _validate_category_name(name):
    name = (name or "").strip()
    if not name:
        raise serializers.ValidationError(_("Portal category name cannot be empty"))
    return name


def _lock_portal_categories():
    categories = list(PortalCategory.objects.select_for_update().order_by("id"))
    categories.sort(key=lambda category: (category.sort_order, category.create_time, category.id))
    return categories


def _resequence_portal_categories(categories):
    for sort_order, category in enumerate(categories):
        category.sort_order = sort_order
    if categories:
        PortalCategory.objects.bulk_update(categories, ["sort_order"])


def get_category_associated_counts(category_ids=None, application_ids=None):
    queryset = linked_on_portal_applications(application_ids=application_ids)
    if category_ids is not None:
        queryset = queryset.filter(portal_category_relations__category_id__in=category_ids)
    return {
        str(row["portal_category_relations__category_id"]): row["count"]
        for row in queryset.values("portal_category_relations__category_id").annotate(count=Count("id", distinct=True))
    }


def _serialize_category(category, associated_count):
    return {
        "id": str(category.id),
        "name": category.name,
        "sort_order": category.sort_order,
        "associated_count": associated_count,
        "create_time": str(category.create_time),
    }


def get_portal_category_tabs(authorized_application_ids):
    applications = on_portal_applications().filter(id__in=authorized_application_ids)
    counts = get_category_associated_counts(application_ids=authorized_application_ids)
    categories = []
    for category in PortalCategory.objects.order_by("sort_order", "create_time", "id").only("id", "name"):
        count = counts.get(str(category.id), 0)
        if count > 0:
            categories.append({"id": str(category.id), "name": category.name, "count": count})
    return {"all_count": applications.count(), "categories": categories}


class PortalCategoryListSerializer(serializers.Serializer):
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        label=_("Portal category name"),
    )

    def list(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        queryset = PortalCategory.objects.order_by("sort_order", "create_time", "id")
        name = (self.validated_data.get("name") or "").strip()
        if name:
            queryset = queryset.filter(name__icontains=name)
        categories = list(queryset)
        counts = get_category_associated_counts(category_ids=[category.id for category in categories])
        return [_serialize_category(category, counts.get(str(category.id), 0)) for category in categories]


class PortalCategoryCreateSerializer(serializers.Serializer):
    names = serializers.ListField(
        child=serializers.CharField(
            required=True,
            allow_blank=True,
            trim_whitespace=True,
            max_length=64,
        ),
        required=True,
        allow_empty=True,
        max_length=20,
        label=_("Portal category names"),
    )

    def validate_names(self, value):
        return [_validate_category_name(name) for name in value]

    def insert(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        names = self.validated_data["names"]
        unique_names = list(dict.fromkeys(names))
        skipped_count = len(names) - len(unique_names)
        created_count = 0

        with transaction.atomic():
            categories = _lock_portal_categories()
            unique_name_set = set(unique_names)
            existing_names = {category.name for category in categories if category.name in unique_name_set}
            next_sort_order = max((category.sort_order for category in categories), default=-1) + 1

            for name in unique_names:
                if name in existing_names:
                    skipped_count += 1
                    continue
                try:
                    with transaction.atomic():
                        PortalCategory.objects.create(name=name, sort_order=next_sort_order)
                except IntegrityError:
                    skipped_count += 1
                    continue
                created_count += 1
                next_sort_order += 1

        return {"created_count": created_count, "skipped_count": skipped_count}


class PortalCategoryRenameSerializer(serializers.Serializer):
    name = serializers.CharField(
        required=True,
        allow_blank=True,
        trim_whitespace=True,
        max_length=64,
        label=_("Portal category name"),
    )

    def validate_name(self, value):
        return _validate_category_name(value)

    def edit(self, category_id, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = _to_uuid(category_id, _("Portal category does not exist"))
        name = self.validated_data["name"]
        with transaction.atomic():
            category = PortalCategory.objects.select_for_update().filter(id=category_id).first()
            if category is None:
                raise AppApiException(500, _("Portal category does not exist"))
            if category.name == name:
                return True
            if PortalCategory.objects.filter(name=name).exclude(id=category.id).exists():
                raise AppApiException(500, _("Portal category name already exists"))
            try:
                with transaction.atomic():
                    category.name = name
                    category.save(update_fields=["name", "update_time"])
            except IntegrityError as exc:
                raise AppApiException(500, _("Portal category name already exists")) from exc
        return True


class PortalCategorySortSerializer(serializers.Serializer):
    category_id = serializers.UUIDField(
        required=True,
        label=_("Portal category ID"),
    )
    target_category_id = serializers.UUIDField(
        required=True,
        label=_("Portal category target ID"),
    )
    position = serializers.ChoiceField(
        choices=("before", "after"),
        required=True,
        label=_("Portal category target position"),
    )

    def sort(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = str(self.validated_data["category_id"])
        target_category_id = str(self.validated_data["target_category_id"])
        position = self.validated_data["position"]

        with transaction.atomic():
            categories = _lock_portal_categories()
            category_ids = [str(category.id) for category in categories]
            if category_id not in category_ids:
                raise AppApiException(500, _("Portal category does not exist"))
            if target_category_id not in category_ids:
                raise AppApiException(500, _("Target portal category does not exist"))

            if category_id != target_category_id:
                moved_category = categories.pop(category_ids.index(category_id))
                target_index = next(
                    index for index, category in enumerate(categories) if str(category.id) == target_category_id
                )
                categories.insert(target_index if position == "before" else target_index + 1, moved_category)
            _resequence_portal_categories(categories)
        return True


class PortalCategoryApplicationsSerializer(serializers.Serializer):
    application_ids = serializers.ListField(
        child=serializers.UUIDField(required=True),
        required=True,
        allow_empty=True,
        label=_("Application IDs"),
    )

    def link(self, category_id, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = _to_uuid(category_id, _("Portal category does not exist"))
        unique_application_ids = list(dict.fromkeys(self.validated_data["application_ids"]))
        with transaction.atomic():
            category = PortalCategory.objects.select_for_update().filter(id=category_id).first()
            if category is None:
                raise AppApiException(500, _("Portal category does not exist"))
            if not unique_application_ids:
                return True

            eligible_ids = set(
                on_portal_applications()
                .select_for_update()
                .filter(id__in=unique_application_ids)
                .values_list("id", flat=True)
            )
            if len(eligible_ids) != len(unique_application_ids):
                raise AppApiException(500, _("Applications must be published and available on the portal"))

            existing_ids = set(
                PortalCategoryApplication.objects.filter(
                    category_id=category.id, application_id__in=eligible_ids
                ).values_list("application_id", flat=True)
            )
            if existing_ids:
                raise AppApiException(500, _("Applications are already linked to this category"))
            PortalCategoryApplication.objects.bulk_create(
                [
                    PortalCategoryApplication(category_id=category.id, application_id=application_id)
                    for application_id in unique_application_ids
                ],
                ignore_conflicts=True,
            )
        return True

    def unlink(self, category_id, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = _to_uuid(category_id, _("Portal category does not exist"))
        with transaction.atomic():
            if not PortalCategory.objects.filter(id=category_id).exists():
                raise AppApiException(500, _("Portal category does not exist"))
            PortalCategoryApplication.objects.filter(
                category_id=category_id, application_id__in=self.validated_data["application_ids"]
            ).delete()
        return True


class PortalCategoryApplicationQuerySerializer(serializers.Serializer):
    tab = serializers.ChoiceField(
        choices=("linked", "unlinked"),
        required=False,
        default="linked",
        label=_("Association status"),
    )
    current_page = serializers.IntegerField(
        required=False,
        default=1,
        min_value=1,
        label=_("Current page"),
    )
    search_field = serializers.ChoiceField(
        choices=("name", "creator"),
        required=False,
        default="name",
        label=_("Search field"),
    )
    keyword = serializers.CharField(
        required=False,
        allow_blank=True,
        label=_("Keyword"),
    )
    workspace_id = serializers.CharField(
        required=False,
        allow_blank=True,
        label=_("Workspace ID"),
    )

    def page(self, category_id, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = _to_uuid(category_id, _("Portal category does not exist"))
        if not PortalCategory.objects.filter(id=category_id).exists():
            raise AppApiException(500, _("Portal category does not exist"))

        linked_queryset = linked_on_portal_applications(category_id)
        if self.validated_data["tab"] == "linked":
            queryset = linked_queryset
        else:
            queryset = on_portal_applications().exclude(id__in=linked_queryset.values("id"))

        keyword = (self.validated_data.get("keyword") or "").strip()
        if keyword:
            if self.validated_data["search_field"] == "creator":
                queryset = queryset.filter(user__nick_name__icontains=keyword)
            else:
                queryset = queryset.filter(name__icontains=keyword)
        workspace_id = (self.validated_data.get("workspace_id") or "").strip()
        if workspace_id:
            queryset = queryset.filter(workspace_id=workspace_id)

        return page_portal_application_queryset(
            queryset,
            self.validated_data["current_page"],
            CATEGORY_APPLICATION_PAGE_SIZE,
        )


class PortalCategoryOptionSerializer(serializers.Serializer):
    def list(self):
        return [
            {"id": str(category.id), "name": category.name}
            for category in PortalCategory.objects.order_by("sort_order", "create_time", "id").only("id", "name")
        ]


class PortalCategoryDeleteSerializer(serializers.Serializer):
    def delete(self, category_id):
        category_id = _to_uuid(category_id, _("Portal category does not exist"))
        with transaction.atomic():
            categories = _lock_portal_categories()
            category = next((item for item in categories if str(item.id) == str(category_id)), None)
            if category is None:
                raise AppApiException(500, _("Portal category does not exist"))
            category.delete()
            categories.remove(category)
            _resequence_portal_categories(categories)
        return True
