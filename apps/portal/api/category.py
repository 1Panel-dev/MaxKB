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

    class BatchDelete(APIMixin):
        @staticmethod
        def get_request():
            return {
                "application/json": {
                    "type": "object",
                    "properties": {
                        "id_list": {
                            "type": "array",
                            "items": {"type": "string", "format": "uuid"},
                            "minItems": 1,
                            "maxItems": 20,
                            "description": "分类ID列表",
                        }
                    },
                    "required": ["id_list"],
                }
            }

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
                    name="current_page",
                    description="当前页码",
                    type=OpenApiTypes.INT,
                    location="path",
                    required=True,
                ),
                OpenApiParameter(
                    name="page_size",
                    description="每页数量",
                    type=OpenApiTypes.INT,
                    location="path",
                    required=True,
                ),
                OpenApiParameter(
                    name="name",
                    description="智能体名称",
                    type=OpenApiTypes.STR,
                    location="query",
                    required=False,
                ),
                OpenApiParameter(
                    name="create_user",
                    description="创建者用户ID",
                    type=OpenApiTypes.STR,
                    location="query",
                    required=False,
                ),
                OpenApiParameter(
                    name="workspace_ids",
                    description="工作空间ID列表",
                    type=OpenApiTypes.STR,
                    many=True,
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
