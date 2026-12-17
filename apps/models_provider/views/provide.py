# coding=utf-8


from common import result
from common.auth.authentication import get_is_permissions
from common.auth.constants.permission_constants import PermissionConstants
from common.auth.constants.role_constants import RoleConstants
from common.result import ResultStringSerializer
from common.auth import TokenAuth
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiResponse, extend_schema
from models_provider.api.provide import ProvideApi
from models_provider.constants.model_provider_constants import ModelProvideConstants
from models_provider.models import Model
from models_provider.serializers.model_serializer import get_default_model_params_setting
from models_provider.tools import cache_base_model_list, get_cached_base_model_list, restore_model_credential
from rest_framework.request import Request
from rest_framework.views import APIView

from common.exception.app_exception import AppUnauthorizedFailed, BadRequest400


def _require_query_params(query_params, names):
    for name in names:
        if not query_params.get(name):
            raise BadRequest400(400, _("%(key)s is required") % {"key": name})


def _get_provider(provider):
    if not provider:
        raise BadRequest400(400, _("provider is required"))
    if provider not in ModelProvideConstants:
        raise BadRequest400(400, _("provider is invalid"))
    return ModelProvideConstants[provider]


def _is_empty_credential_value(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _validate_model_type(provider_handler, model_type):
    if not model_type:
        raise BadRequest400(400, _("model_type is required"))
    model_type_list = [item.get("value") for item in provider_handler.get_model_type_list()]
    if model_type not in model_type_list:
        raise BadRequest400(400, _("model_type is invalid"))


def _validate_required_credential(provider_handler, model_type, credential):
    """按供应商自己的凭证表单校验模型列表查询所需的必填参数。"""
    model_credential = provider_handler.get_model_credential(model_type, "")
    if model_credential is None:
        return
    missing_fields = []
    for field in model_credential.to_form_list():
        if not field.get("required") or not _is_empty_credential_value(credential.get(field.get("field"))):
            continue
        label = field.get("label")
        if isinstance(label, dict):
            label = label.get("label")
        missing_fields.append(str(label or field.get("field")))
    if missing_fields:
        raise BadRequest400(
            400,
            _("The following fields are required: {keys}").format(keys=", ".join(missing_fields)),
        )


def _has_model_create_permission(request):
    auth = getattr(request, "auth", None)
    if auth is None:
        return False
    if get_is_permissions(request)(PermissionConstants.SHARED_MODEL_CREATE, RoleConstants.ADMIN):
        return True
    permissions = getattr(auth, "permissions", None)
    if not isinstance(permissions, dict):
        return False
    create_bit = PermissionConstants.MODEL_CREATE.value.bit()
    for key, value in permissions.items():
        if not isinstance(key, str) or ":w:" not in key or ":r:" in key:
            continue
        if key.split(":w:", 1)[0] not in ("MODEL", "MODEL_WORKSPACE_MANAGE"):
            continue
        if isinstance(value, int) and value & create_bit:
            return True
    return False


def _require_model_edit_permission(request, model_id):
    if getattr(request, "auth", None) is None:
        raise AppUnauthorizedFailed(403, _("No permission to access"))
    if not model_id:
        if not _has_model_create_permission(request):
            raise AppUnauthorizedFailed(403, _("No permission to access"))
        return
    try:
        model = Model.objects.filter(id=model_id).only("id", "workspace_id").first()
    except ValidationError:
        raise AppUnauthorizedFailed(403, _("No permission to access")) from None
    if model is None:
        raise AppUnauthorizedFailed(403, _("No permission to access"))
    if model.workspace_id == "None":
        permissions = (PermissionConstants.SHARED_MODEL_EDIT, RoleConstants.ADMIN)
    else:
        permissions = (
            PermissionConstants.MODEL_EDIT.get_workspace_model_permission(),
            RoleConstants.WORKSPACE_MANAGE.get_workspace_role(),
            PermissionConstants.MODEL_EDIT.get_workspace_permission_workspace_manage_role(),
            PermissionConstants.RESOURCE_MODEL_EDIT,
            RoleConstants.ADMIN,
        )
    if not get_is_permissions(request, workspace_id=model.workspace_id, model_id=str(model.id))(*permissions):
        raise AppUnauthorizedFailed(403, _("No permission to access"))


class Provide(APIView):
    authentication_classes = [TokenAuth]

    @extend_schema(
        methods=["GET"],
        summary=_("Get a list of model suppliers"),
        description=_("Get a list of model suppliers"),
        operation_id=_("Get a list of model suppliers"),  # type: ignore
        responses=ProvideApi.get_response(),
        tags=[_("Model")],  # type: ignore
    )
    def get(self, request: Request):
        model_type = request.query_params.get("model_type")
        if model_type:
            providers = []
            for key in ModelProvideConstants.__members__:
                if (
                    len(
                        [
                            item
                            for item in ModelProvideConstants[key].get_model_type_list()
                            if item["value"] == model_type
                        ]
                    )
                    > 0
                ):
                    providers.append(ModelProvideConstants[key].get_model_provide_info().to_dict())
            return result.success(providers)
        return result.success(ModelProvideConstants.get_provider_info_list())

    class ModelTypeList(APIView):
        authentication_classes = [TokenAuth]

        @extend_schema(
            methods=["GET"],
            summary=_("Get a list of model types"),
            description=_("Get a list of model types"),
            operation_id=_("Get a list of model types"),  # type: ignore
            parameters=ProvideApi.ModelTypeList.get_query_params_api(),
            responses={
                200: ProvideApi.ModelTypeList.get_response(),
                400: OpenApiResponse(
                    response=ResultStringSerializer,
                    description=_("provider is required"),
                ),
            },
            tags=[_("Model")],  # type: ignore
        )
        def get(self, request: Request):
            provider = request.query_params.get("provider")
            return result.success(_get_provider(provider).get_model_type_list())

    class ModelList(APIView):
        authentication_classes = [TokenAuth]

        @extend_schema(
            methods=["GET"],
            summary=_("Example of obtaining model list"),
            description=_("Example of obtaining model list"),
            operation_id=_("Example of obtaining model list"),  # type: ignore
            parameters=ProvideApi.ModelList.get_query_params_api(),
            responses={
                200: ProvideApi.ModelList.get_response(),
                400: OpenApiResponse(
                    response=ResultStringSerializer,
                    description=_("provider is required"),
                ),
            },
            tags=[_("Model")],  # type: ignore
        )
        @staticmethod
        def _filter_model_list(model_list, search):
            if not search:
                return model_list
            search = str(search).strip().lower()
            return [
                model
                for model in model_list
                if search in str(model.get("name", "")).lower() or search in str(model.get("desc", "")).lower()
            ]

        @staticmethod
        def _get_model_list(provider, model_type, api_key, api_base, credential, allow_builtin_fallback=True):
            provider_handler = _get_provider(provider)
            _validate_model_type(provider_handler, model_type)
            if allow_builtin_fallback:
                return provider_handler.get_model_list(
                    model_type, api_key=api_key, api_base=api_base, credential=credential
                )
            return provider_handler.get_model_list(
                model_type,
                api_key=api_key,
                api_base=api_base,
                credential=credential,
                allow_builtin_fallback=False,
            )

        def get(self, request: Request):
            """内置列表查询；带凭证的查询必须走 POST，避免 api_key 出现在 URL/访问日志中。"""
            return result.success(
                self._filter_model_list(
                    self._get_model_list(
                        request.query_params.get("provider"),
                        request.query_params.get("model_type"),
                        None,
                        None,
                        None,
                    ),
                    request.query_params.get("search"),
                )
            )

        def post(self, request: Request):
            """携带凭证的查询走 POST，避免 api_key 出现在 URL/访问日志中。

            取数顺序：实时动态列表 → 缓存 → 内置兜底；实时成功才按 url+key 更新缓存。
            """
            data = request.data or {}
            provider = data.get("provider")
            model_type = data.get("model_type")
            model_id = data.get("model_id")
            api_key = data.get("api_key")
            api_base = data.get("api_base")
            credential = data.get("credential")
            search = data.get("search")

            provider_handler = _get_provider(provider)
            credential = dict(credential) if isinstance(credential, dict) else {}
            if api_key and not credential.get("api_key"):
                credential["api_key"] = api_key
            if api_base and not credential.get("api_base"):
                credential["api_base"] = api_base
            _validate_model_type(provider_handler, model_type)
            _require_model_edit_permission(request, model_id)
            credential = restore_model_credential(provider, model_type, model_id, credential, provider_handler)
            if credential.get("api_key"):
                api_key = credential["api_key"]
            if credential.get("api_base"):
                api_base = credential["api_base"]
            _validate_required_credential(provider_handler, model_type, credential)

            if not (api_key or credential):
                # 未提供凭证：直接返回内置列表，无缓存语义。
                model_list = self._get_model_list(provider, model_type, api_key, api_base, credential)
                return result.success(self._filter_model_list(model_list, search))

            # 1) 实时动态列表（不带内置兜底）
            live_list = self._get_model_list(
                provider, model_type, api_key, api_base, credential, allow_builtin_fallback=False
            )
            if live_list:
                cache_base_model_list(provider, model_type, api_key, api_base, credential, live_list)
                return result.success(self._filter_model_list(live_list, search))

            # 2) 实时无数据 → 读缓存
            if cached_list := get_cached_base_model_list(provider, model_type, None, credential):
                return result.success(self._filter_model_list(cached_list, search))

            # 3) 缓存也没有 → 内置兜底
            fallback_list = self._get_model_list(provider, model_type, api_key, api_base, credential)
            return result.success(self._filter_model_list(fallback_list, search))

    class ModelListCache(APIView):
        authentication_classes = [TokenAuth]

        @extend_schema(
            methods=["POST"],
            summary=_("Get cached model list"),
            description=_("Get cached model list by provider, model type and credential"),
            operation_id=_("Get cached model list"),
            responses=ProvideApi.ModelList.get_response(),
            tags=[_("Model")],  # type: ignore
        )
        def post(self, request: Request):
            """按 url+key 读取已缓存的官方模型列表，未命中返回空数组。

            编辑场景传入 model_id 时，使用模型存储的真实凭证计算缓存 key，
            避免接口返回的加密 api_key 导致 key 不一致。
            """
            data = request.data or {}
            _require_model_edit_permission(request, data.get("model_id"))
            return result.success(
                get_cached_base_model_list(
                    data.get("provider"), data.get("model_type"), data.get("model_id"), data.get("credential")
                )
            )

    class ModelParamsForm(APIView):
        authentication_classes = [TokenAuth]

        @extend_schema(
            methods=["GET"],
            summary=_("Get model default parameters"),
            description=_("Get model default parameters"),
            operation_id=_("Get model default parameters"),  # type: ignore
            parameters=ProvideApi.ModelParamsForm.get_query_params_api(),
            responses={
                200: ProvideApi.ModelParamsForm.get_response(),
                400: OpenApiResponse(
                    response=ResultStringSerializer,
                    description=_("provider is required"),
                ),
            },
            tags=[_("Model")],  # type: ignore
        )
        def get(self, request: Request):
            _require_query_params(request.query_params, ("provider", "model_type", "model_name"))
            provider = request.query_params.get("provider")
            model_type = request.query_params.get("model_type")
            model_name = request.query_params.get("model_name")
            _get_provider(provider)

            return result.success(get_default_model_params_setting(provider, model_type, model_name))

    class ModelForm(APIView):
        authentication_classes = [TokenAuth]

        @extend_schema(
            methods=["GET"],
            summary=_("Get the model creation form"),
            description=_("Get the model creation form"),
            operation_id=_("Get the model creation form"),  # type: ignore
            parameters=ProvideApi.ModelParamsForm.get_query_params_api(),
            responses={
                200: ProvideApi.ModelParamsForm.get_response(),
                400: OpenApiResponse(
                    response=ResultStringSerializer,
                    description=_("provider is required"),
                ),
            },
            tags=[_("Model")],  # type: ignore
        )
        def get(self, request: Request):
            _require_query_params(request.query_params, ("provider", "model_type"))
            provider = request.query_params.get("provider")
            model_type = request.query_params.get("model_type")
            model_name = request.query_params.get("model_name")
            return result.success(_get_provider(provider).get_model_credential(model_type, model_name).to_form_list())
