# -*- coding: utf-8 -*-
import json
import logging
import os
import threading
import time
from typing import Dict

import uuid_utils.compat as uuid
from common.config.embedding_config import ModelManage
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.db.search import native_search
from common.exception.app_exception import AppApiException, BadRequest400, NotFound404
from common.utils.common import get_file_content
from common.utils.rsa_util import rsa_long_decrypt, rsa_long_encrypt
from django.db import transaction
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from maxkb.conf import PROJECT_DIR
from models_provider.base_model_provider import DownModelChunkStatus, ValidCode
from models_provider.constants.model_provider_constants import ModelProvideConstants
from models_provider.models import Model, Status
from models_provider.tools import get_model_credential
from rest_framework import serializers
from system_manage.models import AuthTargetType, WorkspaceUserResourcePermission, WorkspaceUserGroupResourcePermission
from system_manage.models.resource_mapping import ResourceMapping
from system_manage.serializers.resource_mapping_serializers import ResourceMappingSerializer
from system_manage.serializers.user_resource_permission import UserResourcePermissionSerializer
from users.serializers.user import is_workspace_manage_permission_read

logger = logging.getLogger(__name__)


def get_default_model_params_setting(provider, model_type, model_name):
    credential = get_model_credential(provider, model_type, model_name)
    setting_form = credential.get_model_params_setting_form(model_name)
    if setting_form is not None:
        return setting_form.to_form_list()
    return []


def _model_summary(model: Model):
    creator = model.user
    return {
        "id": str(model.id),
        "provider": model.provider,
        "name": model.name,
        "model_type": model.model_type,
        "model_name": model.model_name,
        "status": model.status,
        "meta": model.meta,
        "user_id": model.user_id,
        "username": creator.username if creator else "",
        "nick_name": creator.nick_name if creator else "",
    }


class ModelModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Model
        fields = [
            "id",
            "name",
            "status",
            "model_type",
            "model_name",
            "user",
            "provider",
            "credential",
            "meta",
            "model_params_form",
            "workspace_id",
            "create_time",
            "update_time",
        ]


class ModelCreateRequest(serializers.Serializer):
    name = serializers.CharField(required=True, max_length=64, label=_("model name"))
    provider = serializers.CharField(required=True, label=_("provider"))
    model_type = serializers.CharField(required=True, label=_("model type"))
    model_name = serializers.CharField(required=True, label=_("base model"))
    model_params_form = serializers.ListField(required=False, default=list, label=_("parameter configuration"))
    credential = serializers.DictField(required=True, label=_("certification information"))


class ModelPullManage:
    @staticmethod
    def pull(model: Model, credential: Dict):
        try:
            response = ModelProvideConstants[model.provider].down_model(model.model_type, model.model_name, credential)
            down_model_chunk = {}
            last_update_time = time.time()
            last_snapshot = None

            for chunk in response:
                down_model_chunk[chunk.digest] = chunk.to_dict()
                # chunk.digest 不变时 progress 仍会更新，需按内容判断是否有变化
                current_snapshot = list(down_model_chunk.values())
                if time.time() - last_update_time > 5 and current_snapshot != last_snapshot:
                    current_model = QuerySet(Model).filter(id=model.id).first()
                    if current_model and current_model.status == Status.PAUSE_DOWNLOAD:
                        return
                    QuerySet(Model).filter(id=model.id).update(meta={"down_model_chunk": current_snapshot})
                    last_update_time = time.time()
                    last_snapshot = current_snapshot

            status = Status.ERROR
            message = ""
            for chunk in down_model_chunk.values():
                if chunk.get("status") == DownModelChunkStatus.success.value:
                    status = Status.SUCCESS
                elif chunk.get("status") == DownModelChunkStatus.error.value:
                    message = chunk.get("digest")

            QuerySet(Model).filter(id=model.id).update(meta={"down_model_chunk": [], "message": message}, status=status)
        except Exception as e:
            logger.exception("Model pull failed: model=%s model_name=%s", model.id, model.model_name)
            QuerySet(Model).filter(id=model.id).update(
                meta={"down_model_chunk": [], "message": str(e)}, status=Status.ERROR
            )


class ModelSerializer(serializers.Serializer):
    @staticmethod
    def model_to_dict(model: Model):
        credential = json.loads(rsa_long_decrypt(model.credential))
        return {
            "id": str(model.id),
            "provider": model.provider,
            "name": model.name,
            "model_type": model.model_type,
            "model_name": model.model_name,
            "status": model.status,
            "meta": model.meta,
            "credential": ModelProvideConstants[model.provider]
            .get_model_credential(model.model_type, model.model_name)
            .encryption_dict(credential),
            "workspace_id": model.workspace_id,
            "nick_name": model.user.nick_name if model.user else "",
            "username": model.user.username if model.user else "",
        }

    class Operate(serializers.Serializer):
        id = serializers.UUIDField(required=True, label=_("model id"))
        user_id = serializers.UUIDField(required=False, label=_("user id"))
        workspace_id = serializers.CharField(required=False, label=_("workspace id"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)
            workspace_id = self.data.get("workspace_id")
            model_query = QuerySet(Model).filter(id=self.data.get("id"))
            if workspace_id is not None:
                model_query = model_query.filter(workspace_id=workspace_id)
            model = model_query.first()
            if model is None:
                raise NotFound404(404, _("Model does not exist"))
            if model.workspace_id == "None":
                raise AppApiException(500, _("Shared models cannot be deleted or modified"))

        def one(self, with_valid=False):
            if with_valid:
                self.is_valid(raise_exception=True)
            model = (
                QuerySet(Model)
                .filter(
                    id=self.initial_data.get("id"),
                    workspace_id=self.initial_data.get("workspace_id", "None"),
                )
                .first()
            )
            if model is None:
                raise NotFound404(404, _("Model does not exist"))
            return ModelSerializer.model_to_dict(model)

        def one_meta(self, with_valid=False):
            if with_valid:
                self.is_valid(raise_exception=True)
            model = (
                QuerySet(Model)
                .filter(
                    id=self.initial_data.get("id"),
                    workspace_id=self.initial_data.get("workspace_id", "None"),
                )
                .first()
            )
            if model is None:
                raise NotFound404(404, _("Model does not exist"))
            return {
                "id": str(model.id),
                "provider": model.provider,
                "name": model.name,
                "model_type": model.model_type,
                "model_name": model.model_name,
                "status": model.status,
                "meta": model.meta,
                "workspace_id": model.workspace_id,
            }

        def pause_download(self, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            QuerySet(Model).filter(id=self.data.get("id"), workspace_id=self.data.get("workspace_id")).update(
                status=Status.PAUSE_DOWNLOAD
            )
            return True

        @transaction.atomic
        def delete(self, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            model_id = self.data.get("id")
            model = Model.objects.filter(id=model_id, workspace_id=self.data.get("workspace_id")).first()
            if model is None:
                return True
            QuerySet(WorkspaceUserResourcePermission).filter(target=model_id).delete()
            # TODO : 这里可以添加模型删除的逻辑,需要注意删除模型时的权限和关联关系
            # if model.model_type == 'LLM':
            #     application_count = Application.objects.filter(model_id=model_id).count()
            #     if application_count > 0:
            #         raise AppApiException(500, f"该模型关联了{application_count} 个应用，无法删除该模型。")
            # elif model.model_type == 'EMBEDDING':
            #     dataset_count = DataSet.objects.filter(embedding_model_id=model_id).count()
            #     if dataset_count > 0:
            #         raise AppApiException(500, f"该模型关联了{dataset_count} 个知识库，无法删除该模型。")
            # elif model.model_type == 'TTS':
            #     dataset_count = Application.objects.filter(tts_model_id=model_id).count()
            #     if dataset_count > 0:
            #         raise AppApiException(500, f"该模型关联了{dataset_count} 个应用，无法删除该模型。")
            # elif model.model_type == 'STT':
            #     dataset_count = Application.objects.filter(stt_model_id=model_id).count()
            #     if dataset_count > 0:
            #         raise AppApiException(500, f"该模型关联了{dataset_count} 个应用，无法删除该模型。")
            model.delete()
            ResourceMapping.objects.filter(target_id=model_id).delete()
            return True

        def edit(self, instance: Dict, user_id: str, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            model = (
                QuerySet(Model)
                .filter(id=self.data.get("id"), workspace_id=self.data.get("workspace_id", "None"))
                .first()
            )
            edit_serializer = ModelSerializer.Edit(data={**instance})
            credential, model_credential, provider_handler = edit_serializer.is_valid(model=model)
            model_params_form = edit_serializer.data.get("model_params_form")
            if any(instance.get(key) is not None for key in ("credential", "model_type", "model_name")):
                try:
                    model.status = Status.SUCCESS
                    default_params = {
                        item["field"]: item["default_value"]
                        for item in (model_params_form if model_params_form is not None else model.model_params_form)
                    }
                    # 仅连接凭据或基础模型变化时校验供应商连接，纯名称修改不应依赖外部服务可用性。
                    provider_handler.is_valid_credential(
                        model.model_type, instance.get("model_name"), credential, default_params, raise_exception=True
                    )

                except AppApiException as e:
                    if e.code == ValidCode.model_not_fount:
                        model.status = Status.DOWNLOAD
                    else:
                        raise e
            update_keys = ["credential", "name", "model_type", "model_name", "model_params_form"]
            for update_key in update_keys:
                if update_key in instance and instance.get(update_key) is not None:
                    if update_key == "credential":
                        model_credential_str = json.dumps(credential)
                        model.__setattr__(update_key, rsa_long_encrypt(model_credential_str))
                    else:
                        model.__setattr__(update_key, instance.get(update_key))

            ModelManage.delete_key(str(model.id))
            model.save()
            if model.status == Status.DOWNLOAD:
                thread = threading.Thread(target=ModelPullManage.pull, args=(model, credential))
                thread.start()
            return self.one(with_valid=False)

    class Edit(serializers.Serializer):
        user_id = serializers.CharField(required=False, label=(_("user id")))

        name = serializers.CharField(required=False, max_length=64, label=(_("model name")))

        model_type = serializers.CharField(required=False, label=(_("model type")))

        model_name = serializers.CharField(required=False, label=(_("base model")))

        model_params_form = serializers.ListField(required=False, label=(_("parameter configuration")))

        credential = serializers.DictField(required=False, label=(_("certification information")))
        workspace_id = serializers.CharField(required=False, label=(_("workspace id")))

        @staticmethod
        def _is_endpoint_credential_field(field: str):
            field_name = field.lower()
            return field_name in {"base", "endpoint", "host", "url"} or field_name.endswith(
                ("_base", "_endpoint", "_host", "_url")
            )

        def is_valid(self, model=None, raise_exception=False):
            super().is_valid(raise_exception=True)
            filter_params = {"workspace_id": model.workspace_id}
            if "name" in self.data and self.data.get("name") is not None:
                filter_params["name"] = self.data.get("name")
                if QuerySet(Model).exclude(id=model.id).filter(**filter_params).exists():
                    raise AppApiException(
                        500, _("base model【{model_name}】already exists").format(model_name=self.data.get("name"))
                    )

            model_params_form = self.data.get("model_params_form")
            if model_params_form is not None:
                for index, item in enumerate(model_params_form):
                    if not isinstance(item, dict):
                        raise BadRequest400(
                            400,
                            _("The {index}th item in model_params_form must be a dictionary").format(index=index),
                        )
                    if "field" not in item or "default_value" not in item:
                        raise BadRequest400(
                            400,
                            _("The field and default_value fields are required for the {index}th item").format(
                                index=index
                            ),
                        )

            provider = model.provider
            if provider not in ModelProvideConstants:
                raise BadRequest400(400, _("provider is invalid"))
            provider_handler = ModelProvideConstants[provider]
            model_type = self.data.get("model_type") or model.model_type
            model_type_list = [item.get("value") for item in provider_handler.get_model_type_list()]
            if model_type not in model_type_list:
                raise BadRequest400(400, _("model_type is invalid"))

            ModelSerializer.model_to_dict(model)

            model_name = self.data.get("model_name") or model.model_name
            credential = self.data.get("credential")
            model_credential = provider_handler.get_model_credential(model_type, model_name)
            source_model_credential = json.loads(rsa_long_decrypt(model.credential))
            source_encryption_model_credential = model_credential.encryption_dict(source_model_credential)
            if credential is None:
                credential = source_model_credential
            endpoint_fields = {
                field
                for field in {*source_model_credential.keys(), *credential.keys()}
                if self._is_endpoint_credential_field(field)
            }
            endpoint_changed = any(
                field in credential and credential[field] != source_model_credential.get(field)
                for field in endpoint_fields
            )
            masked_secret_fields = {
                field
                for field, masked_value in source_encryption_model_credential.items()
                if source_model_credential.get(field) != masked_value
            }
            masked_secret_submitted = any(
                field in credential and credential[field] == source_encryption_model_credential[field]
                for field in masked_secret_fields
            )
            if endpoint_changed and masked_secret_submitted:
                raise BadRequest400(400, _("The API URL has changed. Please enter the credential again."))
            if credential is not None:
                for k in source_encryption_model_credential.keys():
                    if k in credential and credential[k] == source_encryption_model_credential[k]:
                        credential[k] = source_model_credential[k]
            return credential, model_credential, provider_handler

    class Create(serializers.Serializer):
        user_id = serializers.UUIDField(required=True, label=_("user id"))
        name = serializers.CharField(required=True, max_length=64, label=_("model name"))
        provider = serializers.CharField(required=True, label=_("provider"))
        model_type = serializers.CharField(required=True, label=_("model type"))
        model_name = serializers.CharField(required=True, label=_("base model"))
        model_params_form = serializers.ListField(required=False, default=list, label=_("parameter configuration"))
        credential = serializers.DictField(required=True, label=_("certification information"))
        workspace_id = serializers.CharField(required=False, label=_("workspace id"), max_length=128)

        def is_valid(self, *, raise_exception=False, workspace_id=None):
            if not super().is_valid(raise_exception=raise_exception):
                return False
            if workspace_id is None:
                workspace_id = self.data.get("workspace_id", "None")
            provider = self.data.get("provider")
            try:
                provider_handler = ModelProvideConstants[provider]
            except KeyError as error:
                raise BadRequest400(400, _("provider is invalid")) from error
            model_type = self.data.get("model_type")
            model_type_list = [item.get("value") for item in provider_handler.get_model_type_list()]
            if model_type not in model_type_list:
                raise BadRequest400(400, _("model_type is invalid"))
            model_params_form = self.data.get("model_params_form")
            if not isinstance(model_params_form, list):
                raise BadRequest400(400, _("model_params_form must be a list"))
            for index, item in enumerate(model_params_form):
                if not isinstance(item, dict):
                    raise BadRequest400(
                        400,
                        _("The {index}th item in model_params_form must be a dictionary").format(index=index),
                    )
                if "field" not in item or "default_value" not in item:
                    raise BadRequest400(
                        400,
                        _("The field and default_value fields are required for the {index}th item").format(index=index),
                    )
            if QuerySet(Model).filter(name=self.data.get("name"), workspace_id=workspace_id).exists():
                raise AppApiException(
                    500, _("base model【{model_name}】already exists").format(model_name=self.data.get("name"))
                )
            default_params = {item["field"]: item["default_value"] for item in model_params_form}
            provider_handler.is_valid_credential(
                self.data.get("model_type"),
                self.data.get("model_name"),
                self.data.get("credential"),
                default_params,
                raise_exception=True,
            )
            return True

        def insert(self, workspace_id, with_valid=True):
            status = Status.SUCCESS
            if with_valid:
                try:
                    self.is_valid(raise_exception=True, workspace_id=workspace_id)
                except AppApiException as e:
                    if e.code == ValidCode.model_not_fount:
                        status = Status.DOWNLOAD
                    else:
                        raise e

            credential = self.data.get("credential")
            model_data = {
                "id": uuid.uuid7(),
                "status": status,
                "user_id": self.data.get("user_id"),
                "name": self.data.get("name"),
                "credential": rsa_long_encrypt(json.dumps(credential)),
                "provider": self.data.get("provider"),
                "model_type": self.data.get("model_type"),
                "model_name": self.data.get("model_name"),
                "model_params_form": self.data.get("model_params_form"),
                "workspace_id": workspace_id,
            }
            model = Model(**model_data)
            try:
                model.save()
                if workspace_id != "None":
                    UserResourcePermissionSerializer(
                        data={
                            "workspace_id": workspace_id,
                            "user_id": self.data.get("user_id"),
                            "auth_target_type": AuthTargetType.MODEL.value,
                        }
                    ).auth_resource(str(model.id))
            except Exception as save_error:
                # 可添加日志记录
                raise AppApiException(500, _("Model saving failed")) from save_error

            if status == Status.DOWNLOAD:
                thread = threading.Thread(target=ModelPullManage.pull, args=(model, credential))
                thread.start()

            return ModelModelSerializer(model).data

    class Query(serializers.Serializer):
        user_id = serializers.CharField(required=True, label=_("User ID"))
        name = serializers.CharField(required=False, max_length=64, label=_("model name"))
        model_type = serializers.CharField(required=False, label=_("model type"))
        model_name = serializers.CharField(required=False, label=_("base model"))
        provider = serializers.CharField(required=False, label=_("provider"))
        create_user = serializers.CharField(required=False, label=_("create user"))
        workspace_id = serializers.CharField(required=False, label=_("workspace id"))

        @staticmethod
        def is_x_pack_ee():
            workspace_user_role_mapping_model = DatabaseModelManage.get_model("workspace_user_role_mapping")
            role_permission_mapping_model = DatabaseModelManage.get_model("role_permission_mapping_model")
            return workspace_user_role_mapping_model is not None and role_permission_mapping_model is not None

        @staticmethod
        def get_workspace_user_group_resource_permission_query_set(workspace_id, user_id):
            return QuerySet(WorkspaceUserGroupResourcePermission).filter(
                auth_target_type="MODEL",
                workspace_id=workspace_id,
                user_group__user_relations__user_id=user_id,
            )

        def list(self, workspace_id, with_valid):
            if with_valid:
                self.is_valid(raise_exception=True)
            user_id = self.data.get("user_id")
            workspace_manage = is_workspace_manage_permission_read(user_id, workspace_id, "MODEL:READ")
            query_params = self._build_query_params(workspace_id, workspace_manage, user_id)
            is_x_pack_ee = self.is_x_pack_ee()
            result = native_search(
                query_params,
                select_string=get_file_content(
                    os.path.join(
                        PROJECT_DIR,
                        "apps",
                        "models_provider",
                        "sql",
                        "list_model.sql"
                        if workspace_manage
                        else ("list_model_user_ee.sql" if is_x_pack_ee else "list_model_user.sql"),
                    )
                ),
            )
            return ResourceMappingSerializer().get_resource_count(result)

        def share_list(self, workspace_id, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            user_id = self.data.get("user_id")
            query_params = self._build_query_params(workspace_id, False, user_id)
            result = [_model_summary(model) for model in query_params.get("model_query_set")]
            return ResourceMappingSerializer().get_resource_count(result)

        def model_list(self, workspace_id, with_valid=True):
            if with_valid:
                self.is_valid(raise_exception=True)
            user_id = self.data.get("user_id")
            workspace_manage = is_workspace_manage_permission_read(user_id, workspace_id, "MODEL:READ")
            queryset = self._build_query_params(workspace_id, workspace_manage, user_id)
            get_authorized_model = DatabaseModelManage.get_model("get_authorized_model")

            shared_queryset = QuerySet(Model).none()
            if get_authorized_model is not None:
                shared_queryset = self._build_query_params("None", False, user_id)["model_query_set"]
                shared_queryset = get_authorized_model(shared_queryset, workspace_id)

            # 构建共享模型和普通模型列表
            shared_model = [_model_summary(model) for model in shared_queryset]

            is_x_pack_ee = self.is_x_pack_ee()
            normal_model = native_search(
                queryset,
                select_string=get_file_content(
                    os.path.join(
                        PROJECT_DIR,
                        "apps",
                        "models_provider",
                        "sql",
                        "list_model.sql"
                        if workspace_manage
                        else ("list_model_user_ee.sql" if is_x_pack_ee else "list_model_user.sql"),
                    )
                ),
            )
            return {"shared_model": shared_model, "model": normal_model}

        def _build_query_params(self, workspace_id, workspace_manage: bool, user_id):
            queryset = QuerySet(Model)
            if workspace_id:
                queryset = queryset.filter(workspace_id=workspace_id)
            for field in ["name", "model_type", "model_name", "provider", "create_user"]:
                value = self.data.get(field)
                if value is not None:
                    if field == "name":
                        queryset = queryset.filter(**{f"{field}__icontains": value})
                    elif field == "create_user":
                        queryset = queryset.filter(user_id=value)
                    else:
                        queryset = queryset.filter(**{field: value})
            queryset = queryset.select_related("user").order_by("-create_time")
            return (
                {
                    "model_query_set": queryset,
                    "workspace_user_resource_permission_query_set": QuerySet(WorkspaceUserResourcePermission).filter(
                        auth_target_type="MODEL", workspace_id=workspace_id, user_id=user_id
                    ),
                    "workspace_user_group_resource_permission_query_set": self.get_workspace_user_group_resource_permission_query_set(
                        workspace_id, user_id
                    ),
                }
                if (not workspace_manage)
                else {
                    "model_query_set": queryset,
                }
            )

        def page(self, current_page, page_size):
            pass

    class ModelParams(serializers.Serializer):
        id = serializers.UUIDField(required=True, label=_("model id"))
        workspace_id = serializers.CharField(required=False, allow_null=True, allow_blank=True, label=_("workspace id"))

        def is_valid(self, *, raise_exception=False):
            super().is_valid(raise_exception=True)

            validated_data = self.validated_data
            model = (
                QuerySet(Model)
                .filter(
                    id=validated_data["id"],
                )
                .first()
            )

            if model is None:
                raise NotFound404(404, _("Model does not exist"))

            workspace_id = validated_data.get("workspace_id")
            if workspace_id is not None and model.workspace_id != workspace_id:
                # 共享模型属于其它工作空间：校验当前工作空间是否已被授权使用，无权才视为不存在。
                get_authorized_model = DatabaseModelManage.get_model("get_authorized_model")
                authorized_model = (
                    get_authorized_model(QuerySet(Model).filter(id=model.id), workspace_id).first()
                    if get_authorized_model is not None
                    else None
                )
                if authorized_model is None:
                    raise NotFound404(404, _("Model does not exist"))
                model = authorized_model

            return model

        def get_model_params(self, with_valid=True):
            model = None
            if with_valid:
                model = self.is_valid(raise_exception=True)
            return model.model_params_form

        def save_model_params_form(self, model_params_form, with_valid=True):
            model = None
            if with_valid:
                model = self.is_valid(raise_exception=True)
            if model.workspace_id != self.validated_data.get("workspace_id"):
                raise NotFound404(404, _("Model does not exist"))
            if model_params_form is None:
                model_params_form = []
            if not isinstance(model_params_form, list):
                raise AppApiException(500, _("model_params_form must be a list"))
            # 还需要校验几个字段：label required default_value
            # 校验每个配置项的必要字段
            for index, param in enumerate(model_params_form):
                if not isinstance(param, dict):
                    raise AppApiException(
                        500, _("The {index}th item in model_params_form must be a dictionary").format(index=index)
                    )

                # 校验 label 字段
                if "label" not in param or param["label"] is None:
                    raise AppApiException(
                        500,
                        _("The label field is required for the {index}th item in model_params_form").format(
                            index=index
                        ),
                    )

            model.model_params_form = model_params_form
            model.save()
            return True


class WorkspaceSharedModelSerializer(serializers.Serializer):
    workspace_id = serializers.CharField(required=True, label=_("workspace id"))
    name = serializers.CharField(required=False, max_length=64, label=_("model name"))
    model_type = serializers.CharField(required=False, label=_("model type"))
    model_name = serializers.CharField(required=False, label=_("base model"))
    provider = serializers.CharField(required=False, label=_("provider"))
    create_user = serializers.CharField(required=False, label=_("create user"))

    def get_share_model_list(self):
        self.is_valid(raise_exception=True)
        workspace_id = self.data.get("workspace_id")

        queryset = self._build_queryset(workspace_id)

        return [_model_summary(model) for model in queryset.select_related("user").order_by("-create_time")]

    def _build_queryset(self, workspace_id):
        queryset = QuerySet(Model)
        if workspace_id:
            get_authorized_model = DatabaseModelManage.get_model("get_authorized_model")
            if get_authorized_model is not None:
                queryset = get_authorized_model(queryset, workspace_id)

        for field in ["name", "model_type", "model_name", "provider", "create_user"]:
            value = self.data.get(field)
            if value is not None:
                if field == "name":
                    queryset = queryset.filter(**{f"{field}__icontains": value})
                elif field == "create_user":
                    queryset = queryset.filter(user_id=value)
                else:
                    queryset = queryset.filter(**{field: value})

        return queryset
