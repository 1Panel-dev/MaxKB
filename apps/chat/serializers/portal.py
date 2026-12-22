# coding=utf-8
"""
@project: MaxKB
@Author：MaxKB
@file： portal.py
@date：2026/8/14
@desc: 门户配置序列化器
"""

from django.core.cache import cache
from django.db.models import Exists, OuterRef
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from application.models import Chat
from application.models.application_access_token import ApplicationAccessToken
from common.auth.handle.impl.chat_user_token import login_type_list
from common.constants.cache_version import Cache_Version
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.db.search import page_search
from portal.serializers.category import get_portal_category_tabs
from portal.serializers.portal import on_portal_applications
from system_manage.models.chat_user import (
    ChatUser,
    ResourceChatUserAuthorize,
    ResourceChatUserGroupAuthorize,
    ResourceType,
    UserGroupRelation,
)


def build_application_setting_dict(setting, show_source):
    return {
        "show_source": show_source,
        "show_history": setting.show_history,
        "draggable": setting.draggable,
        "show_guide": setting.show_guide,
        "avatar": setting.avatar,
        "show_avatar": setting.show_avatar,
        "float_icon": setting.float_icon,
        "disclaimer": setting.disclaimer,
        "disclaimer_value": setting.disclaimer_value,
        "custom_theme": setting.custom_theme or {"theme_color": "", "header_font_color": ""},
        "user_avatar": setting.user_avatar,
        "show_user_avatar": setting.show_user_avatar,
        "show_share": setting.show_share,
        "float_location": setting.float_location or {"x": {"type": "", "value": ""}, "y": {"type": "", "value": ""}},
        "chat_background": setting.chat_background,
    }


def get_application_settings_map(application_ids):
    """批量返回 application_id -> 门户设置信息；license 无效或模型缺失时返回空 dict"""
    application_setting_model = DatabaseModelManage.get_model("application_setting")
    if application_setting_model is None or not application_ids:
        return {}
    license_is_valid = cache.get(
        Cache_Version.SYSTEM.get_key(key="license_is_valid"), version=Cache_Version.SYSTEM.get_version()
    )
    if not license_is_valid:
        return {}
    settings = application_setting_model.objects.filter(application_id__in=application_ids)
    access_tokens = ApplicationAccessToken.objects.filter(application_id__in=application_ids).values_list(
        "application_id", "show_source"
    )
    token_map = {str(application_id): show_source for application_id, show_source in access_tokens}
    return {
        str(setting.application_id): build_application_setting_dict(
            setting, token_map.get(str(setting.application_id), False)
        )
        for setting in settings
    }


class PortalApplicationAuthMixin:
    """门户应用授权过滤公共逻辑"""

    @staticmethod
    def get_authorized_application_ids(user_id, login_type=None, check_login_type=True):
        """
        check_login_type=True（登录会话）：登录认证应用需要包含当前登录方式；
        check_login_type=False（对话用户 API Key）：不校验登录方式，返回授权给该用户的全部应用。
        """
        public_apps = ApplicationAccessToken.objects.filter(
            application_id=OuterRef("id"), authentication=False, is_active=True
        )
        # 非登录用户、或登录方式无效时，仅返回匿名（公开）应用
        invalid_login_type = check_login_type and (not login_type or login_type.upper() not in login_type_list)
        if invalid_login_type or not ChatUser.objects.filter(id=user_id).exists():
            return on_portal_applications().filter(Exists(public_apps)).values_list("id", flat=True)
        # 登录认证应用：登录会话需要应用的登录方式包含当前登录方式（与 chat_user_token.get_auth 保持一致）
        authed_token_exists = ApplicationAccessToken.objects.filter(
            application_id=OuterRef("id"),
            authentication=True,
            is_active=True,
            authentication_value__type="login",
        )
        if check_login_type:
            authed_token_exists = authed_token_exists.filter(authentication_value__login_value__contains=[login_type])
        direct_auth = ResourceChatUserAuthorize.objects.filter(
            resource_id=OuterRef("id"), resource_type=ResourceType.APPLICATION.value, is_auth=True, user_id=user_id
        )
        user_groups = UserGroupRelation.objects.filter(user_id=user_id).values_list("group_id", flat=True)
        group_auth = ResourceChatUserGroupAuthorize.objects.filter(
            resource_id=OuterRef("id"),
            resource_type=ResourceType.APPLICATION.value,
            is_auth=True,
            user_group_id__in=user_groups,
        )
        return (
            on_portal_applications()
            .filter(Exists(public_apps) | (Exists(authed_token_exists) & (Exists(direct_auth) | Exists(group_auth))))
            .values_list("id", flat=True)
        )


class ApplicationResponseSerializer(serializers.Serializer):
    id = serializers.CharField(required=True)
    name = serializers.CharField(required=True)
    desc = serializers.CharField(required=True)
    icon = serializers.CharField(required=True)
    type = serializers.CharField(required=True)
    dialogue_number = serializers.IntegerField(required=True)
    prologue = serializers.CharField(required=True)
    is_publish = serializers.BooleanField(required=True)
    is_portal = serializers.BooleanField(required=True)


class PortalApplicationSerializer(serializers.Serializer):
    class Query(PortalApplicationAuthMixin, serializers.Serializer):
        name = serializers.CharField(
            required=False, allow_blank=True, label=_("Application Name"), help_text=_("Application name")
        )
        category_id = serializers.UUIDField(
            required=False,
            allow_null=True,
            label=_("Portal category ID"),
            help_text=_("Portal category ID"),
        )

        def to_internal_value(self, data):
            if isinstance(data, dict) and isinstance(data.get("category_id"), str) and not data["category_id"].strip():
                data = {**data, "category_id": None}
            return super().to_internal_value(data)

        def get_query_set(self):
            queryset = on_portal_applications()
            name = self.validated_data.get("name")
            if name:
                queryset = queryset.filter(name__icontains=name)
            category_id = self.validated_data.get("category_id")
            if category_id:
                queryset = queryset.filter(portal_category_relations__category_id=category_id).distinct()
            return queryset.order_by("-create_time", "id")

        def page(self, current_page, page_size, user_id, login_type, check_login_type=True, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            queryset = self.get_query_set()
            authorized_application_ids = self.get_authorized_application_ids(user_id, login_type, check_login_type)
            queryset = queryset.filter(id__in=authorized_application_ids)
            page = page_search(
                current_page,
                page_size,
                queryset,
                post_records_handler=lambda app: ApplicationResponseSerializer(app).data,
            )
            return page


class PortalApplicationCategorySerializer(PortalApplicationAuthMixin, serializers.Serializer):
    def list(self, user_id, login_type, check_login_type=True):
        authorized_application_ids = self.get_authorized_application_ids(user_id, login_type, check_login_type)
        category_tabs = get_portal_category_tabs(authorized_application_ids)
        return [
            {"id": None, "name": str(_("All")), "total": category_tabs["all_count"]},
            *[
                {
                    "id": category["id"],
                    "name": category["name"],
                    "total": category["count"],
                }
                for category in category_tabs["categories"]
                if category["count"] > 0
            ],
        ]


def get_recent_chats_map(user_id, application_ids, limit=5):
    """批量返回 application_id -> 该应用最近的 limit 条历史会话及其总数"""
    chats = (
        Chat.objects.filter(chat_user_id=user_id, is_deleted=False, application_id__in=application_ids)
        .order_by("application_id", "-update_time", "id")
        .values("application_id", "id", "abstract", "create_time", "update_time")
    )
    chat_map = {}
    count_map = {}
    for chat in chats:
        key = str(chat["application_id"])
        count_map[key] = count_map.get(key, 0) + 1
        recent = chat_map.setdefault(key, [])
        if len(recent) < limit:
            recent.append(
                {
                    "id": str(chat["id"]),
                    "abstract": chat["abstract"],
                    "create_time": str(chat["create_time"]),
                    "update_time": str(chat["update_time"]),
                }
            )
    return chat_map, count_map


class PortalHistoricalConversationSerializer(serializers.Serializer):
    class Query(PortalApplicationAuthMixin, serializers.Serializer):
        name = serializers.CharField(
            required=False, allow_blank=True, label=_("Application Name"), help_text=_("Application name")
        )
        category_id = serializers.CharField(
            required=False,
            allow_blank=True,
            allow_null=True,
            label=_("Portal category ID"),
            help_text=_("Portal category ID"),
        )

        def get_query_set(self, user_id, login_type, check_login_type=True):
            # 主表是应用：返回用户有权限访问的已发布门户应用
            queryset = on_portal_applications().filter(
                id__in=self.get_authorized_application_ids(user_id, login_type, check_login_type)
            )
            name = self.validated_data.get("name")
            if name:
                queryset = queryset.filter(name__icontains=name)
            category_id = self.validated_data.get("category_id")
            if category_id:
                queryset = queryset.filter(portal_category_relations__category_id=category_id).distinct()
            return queryset.order_by("-create_time", "id")

        def page(self, current_page, page_size, user_id, login_type, check_login_type=True, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            result = page_search(
                current_page,
                page_size,
                self.get_query_set(user_id, login_type, check_login_type),
                post_records_handler=lambda app: {
                    "id": str(app.id),
                    "name": app.name,
                    "icon": app.icon,
                },
            )
            app_ids = [record["id"] for record in result["records"]]
            settings_map = get_application_settings_map(app_ids)
            chat_map, count_map = get_recent_chats_map(user_id, app_ids)
            for record in result["records"]:
                record.update(settings_map.get(record["id"], {}))
                record["conversations"] = chat_map.get(record["id"], [])
                record["count"] = count_map.get(record["id"], 0)
            return result


class PortalConversationQuerySerializer(PortalApplicationAuthMixin, serializers.Serializer):
    """门户单个智能体的历史会话分页查询（懒加载/滚动加载），仅返回摘要，支持摘要模糊查询。"""

    application_id = serializers.UUIDField(required=True, label=_("Application ID"), help_text=_("Application ID"))
    abstract = serializers.CharField(
        required=False, allow_blank=True, label=_("Abstract"), help_text=_("Conversation abstract keyword")
    )

    def _authorize(self, user_id, login_type, check_login_type=True):
        application_id = str(self.data.get("application_id"))
        authorized_ids = {
            str(item) for item in self.get_authorized_application_ids(user_id, login_type, check_login_type)
        }
        if application_id not in authorized_ids:
            raise serializers.ValidationError(_("Application is not authorized"))

    def page(self, current_page, page_size, user_id, login_type, check_login_type=True, with_valid=True):
        if with_valid:
            self.is_valid(raise_exception=True)
        self._authorize(user_id, login_type, check_login_type)
        application_id = self.data.get("application_id")
        queryset = Chat.objects.filter(application_id=application_id, chat_user_id=user_id, is_deleted=False).order_by(
            "-update_time", "id"
        )
        abstract = self.data.get("abstract")
        if abstract:
            queryset = queryset.filter(abstract__icontains=abstract)
        return page_search(
            current_page,
            page_size,
            queryset,
            post_records_handler=lambda chat: {
                "id": str(chat.id),
                "abstract": chat.abstract,
                "create_time": str(chat.create_time),
                "update_time": str(chat.update_time),
            },
        )
