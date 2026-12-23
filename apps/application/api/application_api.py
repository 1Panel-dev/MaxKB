# coding=utf-8
"""
@project: MaxKB
@Author：虎虎
@file： application.py
@date：2025/5/26 16:59
@desc:
"""

from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter
from rest_framework import serializers

from application.serializers.application import (
    ApplicationCreateSerializer,
    ApplicationListResponse,
    ApplicationImportRequest,
    ApplicationEditSerializer,
    TextToSpeechRequest,
    SpeechToTextRequest,
    PlayDemoTextRequest,
    BatchCleanTimeSerializer,
)
from common.mixins.api_mixin import APIMixin
from common.result import ResultSerializer, ResultPageSerializer, DefaultResultSerializer
from knowledge.serializers.common import BatchSerializer, BatchMoveSerializer
from portal.serializers.application import (
    ApplicationBatchPortalCategorySerializer,
    ApplicationBatchPortalResult,
    ApplicationBatchPortalSerializer,
    ApplicationPortalCategorySerializer,
    ApplicationPortalUpSerializer,
)


class ApplicationCreateRequest(ApplicationCreateSerializer.SimplateRequest):
    work_flow = serializers.DictField(required=True, label=_("Workflow Objects"))


class ApplicationCreateResponse(ResultSerializer):
    def get_data(self):
        return ApplicationCreateSerializer.ApplicationResponse()


class ApplicationListResult(ResultSerializer):
    def get_data(self):
        return ApplicationListResponse(many=True)


class ApplicationPageResult(ResultPageSerializer):
    def get_data(self):
        return ApplicationListResponse(many=True)


class ApplicationQueryAPI(APIMixin):
    @staticmethod
    def get_parameters():
        return [
            OpenApiParameter(
                name="workspace_id",
                description="工作空间id",
                type=OpenApiTypes.STR,
                location="path",
                required=True,
            ),
            OpenApiParameter(
                name="current_page",
                description=_("Current page"),
                type=OpenApiTypes.INT,
                location="path",
                required=True,
            ),
            OpenApiParameter(
                name="page_size",
                description=_("Page size"),
                type=OpenApiTypes.INT,
                location="path",
                required=True,
            ),
            OpenApiParameter(
                name="folder_id",
                description=_("folder id"),
                type=OpenApiTypes.STR,
                location="query",
                required=False,
            ),
            OpenApiParameter(
                name="name",
                description=_("Application Name"),
                type=OpenApiTypes.STR,
                location="query",
                required=False,
            ),
            OpenApiParameter(
                name="desc",
                description=_("Application Description"),
                type=OpenApiTypes.STR,
                location="query",
                required=False,
            ),
            OpenApiParameter(
                name="user_id",
                description=_("User ID"),
                type=OpenApiTypes.STR,
                location="query",
                required=False,
            ),
            OpenApiParameter(
                name="publish_status",
                description=_("Publish status") + "(published|unpublished)",
                type=OpenApiTypes.STR,
                location="query",
                required=False,
            ),
        ]

    @staticmethod
    def get_response():
        return ApplicationListResult

    @staticmethod
    def get_page_response():
        return ApplicationPageResult


class ApplicationCreateAPI(APIMixin):
    @staticmethod
    def get_parameters():
        return [
            OpenApiParameter(
                name="workspace_id",
                description="工作空间id",
                type=OpenApiTypes.STR,
                location="path",
                required=True,
            )
        ]

    @staticmethod
    def get_request():
        return ApplicationCreateRequest

    @staticmethod
    def get_response():
        return ApplicationCreateResponse


class ApplicationImportAPI(APIMixin):
    @staticmethod
    def get_parameters():
        ApplicationCreateAPI.get_parameters()

    @staticmethod
    def get_request():
        return ApplicationImportRequest


class ApplicationOperateAPI(APIMixin):
    @staticmethod
    def get_parameters():
        return [
            OpenApiParameter(
                name="workspace_id",
                description="工作空间id",
                type=OpenApiTypes.STR,
                location="path",
                required=True,
            ),
            OpenApiParameter(
                name="application_id",
                description="应用id",
                type=OpenApiTypes.STR,
                location="path",
                required=True,
            ),
        ]


class ApplicationBatchOperateAPI(APIMixin):
    @staticmethod
    def get_parameters():
        return [
            OpenApiParameter(
                name="workspace_id",
                description="工作空间id",
                type=OpenApiTypes.STR,
                location="path",
                required=True,
            )
        ]

    @staticmethod
    def get_request():
        return BatchSerializer

    @staticmethod
    def get_move_request():
        return BatchMoveSerializer

    @staticmethod
    def get_clean_time_request():
        return BatchCleanTimeSerializer


class ApplicationBatchPortalResponse(ResultSerializer):
    def get_data(self):
        return ApplicationBatchPortalResult()


class ApplicationPortalAPI(APIMixin):
    @staticmethod
    def get_up_request():
        return ApplicationPortalUpSerializer

    @staticmethod
    def get_category_request():
        return ApplicationPortalCategorySerializer

    @staticmethod
    def get_batch_request():
        return ApplicationBatchPortalSerializer

    @staticmethod
    def get_batch_category_request():
        return ApplicationBatchPortalCategorySerializer

    @staticmethod
    def get_batch_response():
        return ApplicationBatchPortalResponse


class ApplicationExportAPI(APIMixin):
    @staticmethod
    def get_parameters():
        return ApplicationOperateAPI.get_parameters()

    @staticmethod
    def get_response():
        return DefaultResultSerializer


class ApplicationEditAPI(APIMixin):
    @staticmethod
    def get_request():
        return ApplicationEditSerializer


class ApplicationExportSkillsAPI(APIMixin):
    @staticmethod
    def get_parameters():
        return [
            *ApplicationOperateAPI.get_parameters(),
            OpenApiParameter(
                name="base_url",
                description="MaxKB 访问地址（协议、主机、端口，可带路径前缀），缺省使用当前请求地址",
                type=OpenApiTypes.STR,
                location="query",
                required=False,
            ),
        ]

    @staticmethod
    def get_response():
        return DefaultResultSerializer


class TextToSpeechAPI(APIMixin):
    @staticmethod
    def get_parameters():
        return ApplicationOperateAPI.get_parameters()

    @staticmethod
    def get_request():
        return TextToSpeechRequest

    @staticmethod
    def get_response():
        return DefaultResultSerializer


class SpeechToTextAPI(APIMixin):
    @staticmethod
    def get_parameters():
        return ApplicationOperateAPI.get_parameters()

    @staticmethod
    def get_request():
        return SpeechToTextRequest

    @staticmethod
    def get_response():
        return DefaultResultSerializer


class PlayDemoTextAPI(APIMixin):
    @staticmethod
    def get_parameters():
        return ApplicationOperateAPI.get_parameters()

    @staticmethod
    def get_request():
        return PlayDemoTextRequest

    @staticmethod
    def get_response():
        return DefaultResultSerializer


class ApplicationMoveAPI(ApplicationOperateAPI):
    @staticmethod
    def get_parameters():
        return ApplicationOperateAPI.get_parameters() + [
            OpenApiParameter(
                name="folder_id", description="目标文件夹id", type=OpenApiTypes.STR, location="path", required=True
            )
        ]
