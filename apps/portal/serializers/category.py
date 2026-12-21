# coding=utf-8

from django.db import IntegrityError, connection, transaction
from django.db.models import Count
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from common.exception.app_exception import AppApiException
from portal.models import PortalCategory, PortalCategoryApplication
from portal.serializers.portal import (
    linked_on_portal_applications,
    on_portal_applications,
    page_portal_application_queryset,
)

CATEGORY_APPLICATION_LINK_MAX_SIZE = 100
MAX_PORTAL_CATEGORIES = 20
_PORTAL_CATEGORY_ORDER_LOCK = (0x50434154, 1)


def _validate_category_name(name):
    name = (name or "").strip()
    if not name:
        raise serializers.ValidationError(_("Portal category name cannot be empty"))
    return name


def _lock_portal_categories():
    # Serialize sort_order writes even when the category table is empty.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", _PORTAL_CATEGORY_ORDER_LOCK)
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
        for row in queryset.values("portal_category_relations__category_id").annotate(count=Count("id"))
        if row["portal_category_relations__category_id"] is not None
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
    all_count = applications.count()
    if not counts:
        return {"all_count": all_count, "categories": []}
    category_queryset = (
        PortalCategory.objects.filter(id__in=counts.keys())
        .order_by("sort_order", "create_time", "id")
        .only("id", "name")
    )
    return {
        "all_count": all_count,
        "categories": [
            {"id": str(category.id), "name": category.name, "count": counts[str(category.id)]}
            for category in category_queryset
        ],
    }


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
        allow_empty=False,
        max_length=MAX_PORTAL_CATEGORIES,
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

        with transaction.atomic():
            categories = _lock_portal_categories()
            existing_names = {category.name for category in categories}
            new_names = [name for name in unique_names if name not in existing_names]
            skipped_count += len(unique_names) - len(new_names)

            available_count = max(MAX_PORTAL_CATEGORIES - len(categories), 0)
            create_names = new_names[:available_count]
            skipped_count += len(new_names) - len(create_names)
            limit_exceeded = len(create_names) < len(new_names)
            next_sort_order = max((category.sort_order for category in categories), default=-1) + 1

            new_categories = [
                PortalCategory(name=name, sort_order=next_sort_order + index) for index, name in enumerate(create_names)
            ]
            if new_categories:
                PortalCategory.objects.bulk_create(new_categories)

        if limit_exceeded:
            raise AppApiException(500, _("A maximum of {} portal categories is allowed").format(MAX_PORTAL_CATEGORIES))
        return {"created_count": len(new_categories), "skipped_count": skipped_count}


class PortalCategoryRenameSerializer(serializers.Serializer):
    category_id = serializers.CharField(required=True, label=_("Portal category ID"))
    name = serializers.CharField(
        required=True,
        allow_blank=True,
        trim_whitespace=True,
        max_length=64,
        label=_("Portal category name"),
    )

    def validate_name(self, value):
        return _validate_category_name(value)

    def edit(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = self.validated_data["category_id"]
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
    category_id = serializers.CharField(
        required=True,
        label=_("Portal category ID"),
    )
    target_category_id = serializers.CharField(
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

            if category_id == target_category_id:
                return True

            moved_category = categories.pop(category_ids.index(category_id))
            target_index = next(
                index for index, category in enumerate(categories) if str(category.id) == target_category_id
            )
            categories.insert(target_index if position == "before" else target_index + 1, moved_category)
            _resequence_portal_categories(categories)
        return True


class PortalCategoryApplicationsSerializer(serializers.Serializer):
    category_id = serializers.CharField(required=True, label=_("Portal category ID"))
    application_ids = serializers.ListField(
        child=serializers.CharField(required=True),
        required=True,
        allow_empty=True,
        max_length=CATEGORY_APPLICATION_LINK_MAX_SIZE,
        label=_("Application IDs"),
    )

    def link(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = self.validated_data["category_id"]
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
                .order_by("id")
                .values_list("id", flat=True)
            )
            if len(eligible_ids) != len(unique_application_ids):
                raise AppApiException(500, _("Applications must be published and available on the portal"))

            PortalCategoryApplication.objects.bulk_create(
                [
                    PortalCategoryApplication(category_id=category.id, application_id=application_id)
                    for application_id in unique_application_ids
                ],
                ignore_conflicts=True,
            )
        return True

    def unlink(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = self.validated_data["category_id"]
        with transaction.atomic():
            if not PortalCategory.objects.filter(id=category_id).exists():
                raise AppApiException(500, _("Portal category does not exist"))
            PortalCategoryApplication.objects.filter(
                category_id=category_id, application_id__in=self.validated_data["application_ids"]
            ).delete()
        return True


class PortalCategoryApplicationQuerySerializer(serializers.Serializer):
    category_id = serializers.CharField(required=True, label=_("Portal category ID"))
    name = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        label=_("Application name"),
    )
    create_user = serializers.CharField(
        required=False,
        allow_null=True,
        label=_("Creator"),
    )
    workspace_ids = serializers.ListField(
        child=serializers.CharField(allow_blank=True),
        required=False,
        allow_empty=True,
        allow_null=True,
        label=_("Workspace IDs"),
    )

    def page(self, current_page, page_size, is_linked=True, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = self.validated_data["category_id"]
        if not PortalCategory.objects.filter(id=category_id).exists():
            raise AppApiException(500, _("Portal category does not exist"))

        linked_queryset = linked_on_portal_applications(category_id)
        if is_linked:
            queryset = linked_queryset
        else:
            queryset = on_portal_applications().exclude(id__in=linked_queryset.values("id"))

        name = (self.validated_data.get("name") or "").strip()
        if name:
            queryset = queryset.filter(name__icontains=name)
        create_user = self.validated_data.get("create_user")
        if create_user is not None:
            queryset = queryset.filter(user_id=create_user)
        workspace_ids = [
            workspace_id for workspace_id in self.validated_data.get("workspace_ids") or [] if workspace_id
        ]
        if workspace_ids:
            queryset = queryset.filter(workspace_id__in=workspace_ids)

        return page_portal_application_queryset(queryset, current_page, page_size)


class PortalCategoryOptionSerializer(serializers.Serializer):
    def list(self):
        return [
            {"id": str(category.id), "name": category.name}
            for category in PortalCategory.objects.order_by("sort_order", "create_time", "id").only("id", "name")
        ]


class PortalCategoryDeleteSerializer(serializers.Serializer):
    category_id = serializers.CharField(required=True, label=_("Portal category ID"))

    def delete(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_id = self.validated_data["category_id"]
        with transaction.atomic():
            categories = _lock_portal_categories()
            category = next((item for item in categories if str(item.id) == str(category_id)), None)
            if category is None:
                raise AppApiException(500, _("Portal category does not exist"))
            category.delete()
            categories.remove(category)
            _resequence_portal_categories(categories)
        return True


class PortalCategoryBatchDeleteSerializer(serializers.Serializer):
    id_list = serializers.ListField(
        child=serializers.CharField(required=True),
        required=True,
        allow_empty=False,
        max_length=MAX_PORTAL_CATEGORIES,
        label=_("id list"),
    )

    def delete(self, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        category_ids = list(dict.fromkeys(str(category_id) for category_id in self.validated_data["id_list"]))
        with transaction.atomic():
            categories = _lock_portal_categories()
            category_id_set = {str(category.id) for category in categories}
            if any(category_id not in category_id_set for category_id in category_ids):
                raise AppApiException(500, _("Portal category does not exist"))
            selected_category_id_set = set(category_ids)
            selected_categories = [category for category in categories if str(category.id) in selected_category_id_set]
            PortalCategory.objects.filter(id__in=[category.id for category in selected_categories]).delete()
            _resequence_portal_categories(
                [category for category in categories if str(category.id) not in selected_category_id_set]
            )
        return True
