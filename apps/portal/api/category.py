# coding=utf-8

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter

from common.mixins.api_mixin import APIMixin
from common.result import DefaultResultSerializer


class PortalCategoryAPI(APIMixin):
    class List(APIMixin):
        @staticmethod
        def get_parameters():
            return [
                OpenApiParameter(
                    name="name",
                    description="分类名称搜索",
                    type=OpenApiTypes.STR,
                    location="query",
                    required=False,
                )
            ]

        @staticmethod
        def get_response():
            return DefaultResultSerializer

    class Create(APIMixin):
        @staticmethod
        def get_request():
            return {
                "application/json": {
                    "type": "object",
                    "properties": {
                        "names": {
                            "type": "array",
                            "items": {"type": "string"},
                            "minItems": 1,
                            "maxItems": 20,
                            "description": "分类名称列表",
                        }
                    },
                    "required": ["names"],
                }
            }

        @staticmethod
        def get_response():
            return DefaultResultSerializer

    class Rename(APIMixin):
        @staticmethod
        def get_request():
            return {
                "application/json": {
                    "type": "object",
                    "properties": {"name": {"type": "string", "description": "分类名称"}},
                    "required": ["name"],
                }
            }

        @staticmethod
        def get_response():
            return DefaultResultSerializer

    class Delete(APIMixin):
        @staticmethod
        def get_response():
            return DefaultResultSerializer

    class Sort(APIMixin):
        @staticmethod
        def get_request():
            return {
                "application/json": {
                    "type": "object",
                    "properties": {
                        "category_id": {
                            "type": "string",
                            "format": "uuid",
                            "description": "被移动的分类ID",
                        },
                        "target_category_id": {
                            "type": "string",
                            "format": "uuid",
                            "description": "目标分类ID",
                        },
                        "position": {
                            "type": "string",
                            "enum": ["before", "after"],
                            "description": "移动到目标分类之前或之后",
                        },
                    },
                    "required": ["category_id", "target_category_id", "position"],
                }
            }

        @staticmethod
        def get_response():
            return DefaultResultSerializer

    class Applications(APIMixin):
        @staticmethod
        def get_parameters():
            return [
                OpenApiParameter(
                    name="category_id",
                    description="分类ID",
                    type=OpenApiTypes.UUID,
                    location="path",
                    required=True,
                ),
                OpenApiParameter(
                    name="tab",
                    description="关联状态：linked 或 unlinked",
                    type=OpenApiTypes.STR,
                    location="query",
                    required=False,
                ),
                OpenApiParameter(
                    name="current_page",
                    description="当前页码",
                    type=OpenApiTypes.INT,
                    location="query",
                    required=False,
                ),
                OpenApiParameter(
                    name="search_field",
                    description="搜索字段：name 或 creator",
                    type=OpenApiTypes.STR,
                    location="query",
                    required=False,
                ),
                OpenApiParameter(
                    name="keyword",
                    description="搜索关键字",
                    type=OpenApiTypes.STR,
                    location="query",
                    required=False,
                ),
                OpenApiParameter(
                    name="workspace_id",
                    description="工作空间ID",
                    type=OpenApiTypes.STR,
                    location="query",
                    required=False,
                ),
            ]

        @staticmethod
        def get_response():
            return DefaultResultSerializer

    class ApplicationsOperate(APIMixin):
        @staticmethod
        def get_request():
            return {
                "application/json": {
                    "type": "object",
                    "properties": {
                        "application_ids": {
                            "type": "array",
                            "items": {"type": "string", "format": "uuid"},
                            "description": "应用ID列表",
                        }
                    },
                    "required": ["application_ids"],
                }
            }

        @staticmethod
        def get_response():
            return DefaultResultSerializer

    class Options(APIMixin):
        @staticmethod
        def get_response():
            return DefaultResultSerializer
