# coding=utf-8
"""
@project: MaxKB
@Author：虎
@file： tools.py
@date：2024/7/22 11:18
@desc:
"""

import hashlib
import json
from typing import Dict

from common.config.embedding_config import ModelManage
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.exception.app_exception import BadRequest400, NotFound404
from common.utils.common import get_sha256_hash
from common.utils.rsa_util import rsa_long_decrypt
from django.core.cache import cache
from django.db import connection
from django.db.models import QuerySet
from django.utils.translation import gettext_lazy as _
from models_provider.base_model_provider import MaxKBBaseModel, ModelTypeConst, is_endpoint_credential_field
from models_provider.constants.model_provider_constants import ModelProvideConstants
from models_provider.models import Model


def get_model_(provider, model_type, model_name, credential, model_id, use_local=False, **kwargs):
    """
    获取模型实例
    @param provider:   供应商
    @param model_type: 模型类型
    @param model_name: 模型名称
    @param credential: 认证信息
    @param model_id:   模型id
    @param use_local:  是否调用本地模型 只适用于本地供应商
    @return: 模型实例
    """
    model = get_provider(provider).get_model(
        model_type,
        model_name,
        json.loads(rsa_long_decrypt(credential)),
        model_id=model_id,
        use_local=use_local,
        streaming=True,
        **kwargs,
    )
    return model


def get_model(model_instance, /, **kwargs):
    """
    获取模型实例
    @param model_instance: model 数据库Model实例对象
    @return: 模型实例
    """
    return get_model_(
        model_instance.provider,
        model_instance.model_type,
        model_instance.model_name,
        model_instance.credential,
        str(model_instance.id),
        **kwargs,
    )


def get_provider(provider):
    """
    获取供应商实例
    @param provider: 供应商字符串
    @return: 供应商实例
    """
    return ModelProvideConstants[provider]


def get_model_list(provider, model_type):
    """
    获取模型列表
    @param provider:   供应商字符串
    @param model_type: 模型类型
    @return:  模型列表
    """
    return get_provider(provider).get_model_list(model_type)


def get_model_credential(provider, model_type, model_name):
    """
    获取模型认证实例
    @param provider:   供应商字符串
    @param model_type: 模型类型
    @param model_name: 模型名称
    @return:  认证实例对象
    """
    return get_provider(provider).get_model_credential(model_type, model_name)


def get_model_type_list(provider):
    """
    获取模型类型列表
    @param provider:  供应商字符串
    @return:  模型类型列表
    """
    return get_provider(provider).get_model_type_list()


def is_valid_credential(
    provider, model_type, model_name, model_credential: Dict[str, object], model_params, raise_exception=False
):
    """
    校验模型认证参数
    @param provider:         供应商字符串
    @param model_type:       模型类型
    @param model_name:       模型名称
    @param model_credential: 模型认证数据
    @param raise_exception:  是否抛出错误
    @return: True|False
    """
    return get_provider(provider).is_valid_credential(
        model_type, model_name, model_credential, model_params, raise_exception
    )


def workspace_models(workspace_id):
    """Models owned by this workspace and system models shared with it."""
    if not workspace_id:
        return Model.objects.none()
    local = Model.objects.filter(workspace_id=workspace_id)
    get_authorized_model = DatabaseModelManage.get_model("get_authorized_model")
    if workspace_id == "None" or get_authorized_model is None:
        return local
    return local | get_authorized_model(Model.objects.filter(workspace_id="None"), workspace_id)


def get_model_by_id(_id, workspace_id):
    model = workspace_models(workspace_id).filter(id=_id).first()
    if not connection.in_atomic_block:
        connection.close()
    if model is None:
        raise NotFound404(404, _("Model does not exist"))
    return model


def get_llm_model_by_id(model_id, workspace_id):
    model = get_model_by_id(model_id, workspace_id)
    if model.model_type != ModelTypeConst.LLM.name:
        raise BadRequest400(400, _("Model does not exists or is not an LLM model"))
    return model


def get_workspace_model_default_form_data(model_id, workspace_id):
    model = get_model_by_id(model_id, workspace_id)
    credential = get_model_credential(model.provider, model.model_type, model.model_name)
    return credential.get_model_params_setting_form(model.model_name).get_default_form_data()


def get_model_default_params(model):
    def convert_to_int(value):
        if isinstance(value, str):
            try:
                return int(value)
            except ValueError:
                return value
        return value

    return {p.get("field"): convert_to_int(p.get("default_value")) for p in model.model_params_form}


def reset_model_params(default_model_params, /, **kwargs):
    result = {}
    for key, value in default_model_params.items():
        _value = kwargs.get(key) if kwargs.get(key) is not None else default_model_params.get(key)
        if _value is not None:
            result[key] = _value
    return result


def get_model_runtime_params(model, settings):
    """Only configured inference parameters may be supplied by a model user."""
    defaults = get_model_default_params(model)
    if model.model_type == ModelTypeConst.RERANKER.name:
        defaults.setdefault("top_n", 3)
    if model.model_type == ModelTypeConst.LLM.name:
        defaults = MaxKBBaseModel.filter_optional_params(defaults)
    return reset_model_params(defaults, **(settings or {}))


def get_model_instance(model, settings):
    params = get_model_runtime_params(model, settings)
    config = (model.provider, model.model_type, model.model_name, model.credential, params)
    config_key = get_sha256_hash(json.dumps(config, sort_keys=True))
    return ModelManage.get_model(str(model.id), lambda _id: get_model(model, **params), config_key=config_key)


def get_model_instance_by_model_workspace_id(model_id, workspace_id, **kwargs):
    """
    获取模型实例,根据模型相关数据
    @param model_id:        模型id
    @param workspace_id:    工作空间id
    @return:                模型实例
    """
    model = get_model_by_id(model_id, workspace_id)
    return get_model_instance(model, kwargs)


def _resolve_base_model_credential_parts(api_key, api_base, credential):
    # url/key 的取值口径在「写缓存」和「读缓存」必须完全一致
    credential = credential or {}
    url = api_base or credential.get("api_base") or credential.get("base_url") or ""
    key = api_key or ""
    if not key:
        for name in ("api_key", "dashscope_api_key", "apikey", "access_key", "access_key_id", "token"):
            value = credential.get(name)
            if value:
                key = value
                break
    return url, key


def get_base_model_list_cache_key(provider, model_type, api_key, api_base, credential):
    # 按「供应商 + 模型类型 + url + key」缓存，同一凭证只拉取一次官方模型列表
    url, key = _resolve_base_model_credential_parts(api_key, api_base, credential)
    digest = hashlib.md5(f"{provider}:{model_type}:{url}:{key}".encode()).hexdigest()
    return f"base_model_list:{digest}"


def cache_base_model_list(provider, model_type, api_key, api_base, credential, model_list):
    if model_list:
        cache.set(
            get_base_model_list_cache_key(provider, model_type, api_key, api_base, credential),
            model_list,
            timeout=None,
        )


def _get_credential_endpoints(credential):
    endpoints = {}
    for field, value in credential.items():
        normalized = str(value or "").strip().rstrip("/")
        if normalized and is_endpoint_credential_field(field):
            endpoints[field] = normalized
    return endpoints


def restore_model_credential(provider, model_type, model_id, credential, provider_handler=None):
    """用已保存模型的真实凭证替换编辑表单中未改动的脱敏字段。"""
    if not model_id or not isinstance(credential, dict):
        return credential
    model = QuerySet(Model).filter(id=model_id, provider=provider, model_type=model_type).first()
    if model is None:
        return credential
    try:
        source_credential = json.loads(rsa_long_decrypt(model.credential))
        if _get_credential_endpoints(credential) != _get_credential_endpoints(source_credential):
            return credential
        provider_handler = provider_handler or ModelProvideConstants[provider]
        encrypted_credential = provider_handler.get_model_credential(model_type, model.model_name).encryption_dict(
            source_credential
        )
        restored = dict(credential)
        for key, encrypted_value in encrypted_credential.items():
            if key in restored and restored[key] == encrypted_value:
                restored[key] = source_credential.get(key)
        return restored
    except Exception:
        return credential


def get_cached_base_model_list(provider, model_type, model_id=None, credential=None):
    """按 url+key 读取缓存的官方模型列表，未命中返回空列表。

    编辑场景传 model_id 时，用模型存储的真实凭证计算 key，
    避免接口返回的加密 api_key 导致 key 不一致；解密失败时回退请求中的凭证。
    """
    if model_id:
        try:
            model = QuerySet(Model).filter(id=model_id).first()
            if model:
                credential = json.loads(rsa_long_decrypt(model.credential))
                provider, model_type = model.provider, model.model_type
        except Exception:
            pass
    cached = cache.get(get_base_model_list_cache_key(provider, model_type, None, None, credential))
    return cached or []
