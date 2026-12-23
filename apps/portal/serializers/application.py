# coding=utf-8
"""智能体门户上下架与分类关联。"""

from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.models import Application
from common.exception.app_exception import AppApiException
from common.utils.logger import maxkb_logger
from portal.models import PortalCategory, PortalCategoryApplication
from portal.serializers.category import MAX_PORTAL_CATEGORIES


class ApplicationPortalCategorySerializer(serializers.Serializer):
    category_ids = serializers.ListField(
        child=serializers.UUIDField(required=True),
        required=True,
        allow_empty=True,
        max_length=MAX_PORTAL_CATEGORIES,
        label=_("Portal category IDs"),
    )


class ApplicationPortalUpSerializer(ApplicationPortalCategorySerializer):
    category_ids = serializers.ListField(
        child=serializers.UUIDField(required=True),
        required=False,
        allow_empty=True,
        max_length=MAX_PORTAL_CATEGORIES,
        label=_("Portal category IDs"),
    )


class ApplicationBatchPortalSerializer(serializers.Serializer):
    id_list = serializers.ListField(
        child=serializers.UUIDField(required=True), required=True, allow_empty=False, label=_("id list")
    )

    def validate_id_list(self, value):
        return list(dict.fromkeys(str(application_id) for application_id in value))


class ApplicationBatchPortalCategorySerializer(ApplicationBatchPortalSerializer, ApplicationPortalCategorySerializer):
    pass


class ApplicationBatchPortalResult(serializers.Serializer):
    success_count = serializers.IntegerField(label=_("Success count"))
    failed_count = serializers.IntegerField(label=_("Failed count"))


def get_application_category_ids(application_ids):
    """批量查询智能体关联的分类 ID，按分类排序返回。"""
    category_ids = {str(application_id): [] for application_id in application_ids}
    relations = (
        PortalCategoryApplication.objects.filter(application_id__in=application_ids)
        .order_by("category__sort_order", "category__create_time", "category_id")
        .values_list("application_id", "category_id")
    )
    for application_id, category_id in relations:
        category_ids[str(application_id)].append(str(category_id))
    return category_ids


def append_category_ids(applications):
    """为智能体列表行补充 category_ids。"""
    category_ids = get_application_category_ids([application["id"] for application in applications])
    for application in applications:
        application["category_ids"] = category_ids[str(application["id"])]
    return applications


def validate_portal_categories(category_ids, *, lock=False):
    category_ids = set(category_ids)
    if not category_ids:
        return []
    queryset = PortalCategory.objects.filter(id__in=category_ids).order_by("id")
    if lock:
        queryset = queryset.select_for_update()
    categories = list(queryset)
    if len(categories) != len(category_ids):
        raise AppApiException(500, _("Portal category does not exist"))
    return categories


def _lock_application(application_id, workspace_id):
    application = Application.objects.select_for_update().filter(id=application_id, workspace_id=workspace_id).first()
    if application is None:
        raise AppApiException(500, _("Application id does not exist"))
    return application


def _add_categories(application, categories):
    PortalCategoryApplication.objects.bulk_create(
        [PortalCategoryApplication(category=category, application=application) for category in categories],
        ignore_conflicts=True,
    )


# 以下操作均先锁分类、再锁智能体，与分类侧的关联操作保持一致的加锁顺序。


@transaction.atomic
def portal_up(application_id, workspace_id, category_ids=None):
    """上架到门户。category_ids 为 None 时不处理分类；已上架的智能体追加分类并保留原关联。"""
    categories = validate_portal_categories(category_ids or [], lock=True)
    application = _lock_application(application_id, workspace_id)
    if not application.is_publish:
        raise AppApiException(500, _("Only published applications can be published to Portal"))
    if category_ids is not None:
        if not application.is_portal:
            # 清理历史下架时遗留的关联，避免重新上架后恢复旧分类。
            PortalCategoryApplication.objects.filter(application=application).delete()
        _add_categories(application, categories)
    application.is_portal = True
    application.save(update_fields=["is_portal", "update_time"])
    return True


@transaction.atomic
def portal_down(application_id, workspace_id):
    """从门户下架并清空分类关联；未上架时返回 False。"""
    application = _lock_application(application_id, workspace_id)
    if not application.is_portal:
        return False
    PortalCategoryApplication.objects.filter(application=application).delete()
    application.is_portal = False
    application.save(update_fields=["is_portal", "update_time"])
    return True


@transaction.atomic
def edit_portal_categories(application_id, workspace_id, category_ids):
    """全量覆盖已上架智能体的分类。"""
    categories = validate_portal_categories(category_ids, lock=True)
    application = _lock_application(application_id, workspace_id)
    if not (application.is_publish and application.is_portal):
        raise AppApiException(500, _("Applications must be published and available on the portal"))
    PortalCategoryApplication.objects.filter(application=application).exclude(category__in=categories).delete()
    _add_categories(application, categories)
    return True


def batch_portal_operate(application_ids, operate):
    """逐个智能体独立事务执行；operate 返回 False 表示跳过，不计入成功或失败。"""
    success_count = failed_count = 0
    for application_id in application_ids:
        try:
            if operate(application_id):
                success_count += 1
        except AppApiException:
            failed_count += 1
        except Exception as e:
            maxkb_logger.error(f"Batch portal operation failed for application {application_id}: {e}", exc_info=True)
            failed_count += 1
    return {"success_count": success_count, "failed_count": failed_count}
