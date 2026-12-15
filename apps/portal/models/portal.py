# coding=utf-8

import uuid_utils.compat as uuid
from django.contrib.postgres.fields import ArrayField
from common.mixins.app_model_mixin import AppModelMixin
from django.db import models


class Portal(AppModelMixin):
    """
    门户配置
    """

    id = models.UUIDField(primary_key=True, max_length=128, default=uuid.uuid7, editable=False, verbose_name="主键id")

    # 基础信息
    name = models.CharField(max_length=64, verbose_name="门户名称", default="智能体门户")

    description = models.TextField(null=True, blank=True, max_length=256, verbose_name="门户描述")

    logo = models.CharField(max_length=512, null=True, blank=True, verbose_name="门户Logo地址", default="./favicon.ico")

    enable_public_access = models.BooleanField(default=True, verbose_name="是否开启公开访问")
    # API服务配置
    enable_api = models.BooleanField(default=True, verbose_name="是否开启API服务")

    enable_agent_mcp_service = models.BooleanField(default=True, verbose_name="是否开启智能体MCP服务")

    enable_knowledge_base_api = models.BooleanField(default=True, verbose_name="是否开启知识库API")

    # 身份认证配置
    enable_auth = models.BooleanField(default=False, verbose_name="是否开启身份认证")

    auth_config = models.JSONField(default=dict, blank=True, verbose_name="身份认证配置")

    enable_cors = models.BooleanField(default=False, verbose_name="是否开启跨域设置")

    cross_domain_list = ArrayField(
        verbose_name="跨域列表", base_field=models.CharField(max_length=512, blank=True), default=list
    )

    class Meta:
        db_table = "portal"


class PortalCategory(AppModelMixin):
    """门户一级分类"""

    id = models.UUIDField(primary_key=True, max_length=128, default=uuid.uuid7, editable=False, verbose_name="主键id")
    name = models.CharField(max_length=64, unique=True, verbose_name="分类名称")
    sort_order = models.PositiveIntegerField(default=0, db_index=True, verbose_name="排序")
    applications = models.ManyToManyField(
        "application.Application",
        through="PortalCategoryApplication",
        related_name="portal_categories",
        blank=True,
    )

    class Meta:
        db_table = "portal_category"
        ordering = ["sort_order", "create_time", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["sort_order"],
                name="uniq_portal_category_sort_order",
                deferrable=models.Deferrable.DEFERRED,
            )
        ]


class PortalCategoryApplication(AppModelMixin):
    """门户分类与智能体的关联关系"""

    id = models.UUIDField(primary_key=True, max_length=128, default=uuid.uuid7, editable=False, verbose_name="主键id")
    category = models.ForeignKey(
        PortalCategory,
        on_delete=models.CASCADE,
        related_name="application_relations",
        verbose_name="分类",
    )
    application = models.ForeignKey(
        "application.Application",
        on_delete=models.CASCADE,
        related_name="portal_category_relations",
        verbose_name="智能体",
    )

    class Meta:
        db_table = "portal_category_application"
        constraints = [
            models.UniqueConstraint(
                fields=["category", "application"],
                name="uniq_portal_category_application",
            )
        ]


def get_portal_setting(field):
    """
    读取门户开关；门户未初始化时取字段默认值
    """
    value = Portal.objects.values_list(field, flat=True).first()
    return Portal._meta.get_field(field).default if value is None else value


def get_portal_settings(*fields):
    """
    一次查询读取多个门户配置；门户未初始化或字段为空时取字段默认值
    """
    row = Portal.objects.values_list(*fields).first() or (None,) * len(fields)
    return {
        field: Portal._meta.get_field(field).default if value is None else value for field, value in zip(fields, row)
    }
