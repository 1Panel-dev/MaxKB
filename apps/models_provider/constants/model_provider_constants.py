# coding=utf-8
import importlib
import os
import threading
from typing import Iterator

from django.utils.translation import gettext_lazy as _

# 供应商注册表：模型供应商不再用 Enum 硬编码实例，而是注册为"模块路径 + 类名"的
# 惰性工厂。__getitem__ 首次访问某供应商时才 importlib 加载对应模块并缓存实例，
# 因此导入 models_provider 时不会连带加载 21 个供应商的重依赖（openai/bedrock/
# gemini/azure 等），只在真正使用某个供应商时按需加载，从而加快启动、降低内存。


class _ProviderRegistry:
    def __init__(self):
        self._factories: dict[str, tuple[str, str]] = {}
        self._provider_info: dict[str, tuple[str, str, tuple[str, ...]]] = {}
        self._instances: dict[str, object] = {}
        self._lock = threading.Lock()

    def register(
        self,
        name: str,
        provider_dir: str,
        class_name: str,
        display_name: str,
        icon_name: str,
        model_types: tuple[str, ...],
    ) -> "_ProviderRegistry":
        self._factories[name] = (f"models_provider.impl.{provider_dir}.{provider_dir}", class_name)
        self._provider_info[name] = (display_name, icon_name, model_types)
        return self

    def __getitem__(self, name: str):
        instance = self._instances.get(name)
        if instance is None:
            with self._lock:
                instance = self._instances.get(name)
                if instance is None:
                    module_path, class_name = self._factories[name]
                    module = importlib.import_module(module_path)
                    instance = getattr(module, class_name)()
                    self._instances[name] = instance
        return instance

    def __iter__(self) -> Iterator[str]:
        return iter(self._factories)

    def __contains__(self, name: object) -> bool:
        return name in self._factories

    def __len__(self) -> int:
        return len(self._factories)

    def get_provider_info_list(self, model_type: str | None = None) -> list[dict]:
        """返回供应商展示信息，不加载供应商实现及其重型依赖。"""
        from common.utils.common import get_file_content
        from maxkb.conf import PROJECT_DIR

        provider_info_list = []
        for name, (display_name, icon_name, model_types) in self._provider_info.items():
            if model_type is not None and model_type not in model_types:
                continue
            provider_dir = self._factories[name][0].rsplit(".", 1)[-1]
            icon = get_file_content(
                os.path.join(PROJECT_DIR, "apps", "models_provider", "impl", provider_dir, "icon", icon_name)
            )
            provider_info_list.append({"provider": name, "name": display_name, "icon": icon})
        return provider_info_list

    @property
    def __members__(self) -> dict:
        return self._factories


ModelProvideConstants = (
    _ProviderRegistry()
    .register(
        "model_azure_provider",
        "azure_model_provider",
        "AzureModelProvider",
        "Azure OpenAI",
        "azure_icon_svg",
        ("LLM", "EMBEDDING", "STT", "TTS", "IMAGE", "TTI"),
    )
    .register(
        "model_qianfan_provider",
        "qianfan_model_provider",
        "QianfanModelProvider",
        _("Thousand sails large model"),
        "qianfan_icon_svg",
        ("LLM", "EMBEDDING", "IMAGE", "TTI", "RERANKER", "ITV"),
    )
    .register(
        "model_ollama_provider",
        "ollama_model_provider",
        "OllamaModelProvider",
        "Ollama",
        "ollama_icon_svg",
        ("LLM", "EMBEDDING", "IMAGE", "RERANKER"),
    )
    .register(
        "model_openai_provider",
        "openai_model_provider",
        "OpenAIModelProvider",
        "OpenAI",
        "openai_icon_svg",
        ("LLM", "EMBEDDING", "STT", "TTS", "IMAGE", "TTI"),
    )
    .register(
        "model_docker_ai_provider",
        "docker_ai_model_provider",
        "DockerModelProvider",
        "Docker AI",
        "docker_ai_icon_svg",
        ("LLM", "EMBEDDING", "RERANKER"),
    )
    .register(
        "model_kimi_provider",
        "kimi_model_provider",
        "KimiModelProvider",
        "Kimi",
        "kimi_icon_svg",
        ("LLM",),
    )
    .register(
        "model_zhipu_provider",
        "zhipu_model_provider",
        "ZhiPuModelProvider",
        _("zhipu AI"),
        "zhipuai_icon_svg",
        ("LLM", "IMAGE", "TTI"),
    )
    .register(
        "model_xf_provider",
        "xf_model_provider",
        "XunFeiModelProvider",
        _("iFlytek Spark"),
        "xf_icon_svg",
        ("LLM", "EMBEDDING", "STT", "TTS", "IMAGE"),
    )
    .register(
        "model_deepseek_provider",
        "deepseek_model_provider",
        "DeepSeekModelProvider",
        "DeepSeek",
        "deepseek_icon_svg",
        ("LLM",),
    )
    .register(
        "model_gemini_provider",
        "gemini_model_provider",
        "GeminiModelProvider",
        "Gemini",
        "gemini_icon_svg",
        ("LLM", "EMBEDDING", "STT", "IMAGE", "TTI", "TTV", "ITV"),
    )
    .register(
        "model_volcanic_engine_provider",
        "volcanic_engine_model_provider",
        "VolcanicEngineModelProvider",
        _("volcano engine"),
        "volcanic_engine_icon_svg",
        ("LLM", "EMBEDDING", "STT", "TTS", "IMAGE", "TTI", "TTV", "ITV"),
    )
    .register(
        "model_tencent_provider",
        "tencent_model_provider",
        "TencentModelProvider",
        _("Tencent Cloud"),
        "tencent_icon_svg",
        ("LLM", "EMBEDDING", "STT", "IMAGE", "TTI", "TTV", "ITV"),
    )
    .register(
        "model_aws_bedrock_provider",
        "aws_bedrock_model_provider",
        "BedrockModelProvider",
        "Amazon Bedrock",
        "bedrock_icon_svg",
        ("LLM", "EMBEDDING", "IMAGE", "RERANKER"),
    )
    .register(
        "model_local_provider",
        "local_model_provider",
        "LocalModelProvider",
        _("local model"),
        "local_icon_svg",
        ("EMBEDDING", "RERANKER"),
    )
    .register(
        "model_xinference_provider",
        "xinference_model_provider",
        "XinferenceModelProvider",
        "Xorbits Inference",
        "xinference_icon_svg",
        ("LLM", "EMBEDDING", "STT", "TTS", "IMAGE", "TTI", "RERANKER"),
    )
    .register(
        "model_vllm_provider",
        "vllm_model_provider",
        "VllmModelProvider",
        "vLLM",
        "vllm_icon_svg",
        ("LLM", "EMBEDDING", "STT", "IMAGE", "RERANKER"),
    )
    .register(
        "aliyun_bai_lian_model_provider",
        "aliyun_bai_lian_model_provider",
        "AliyunBaiLianModelProvider",
        _("Alibaba Cloud Bailian"),
        "aliyun_bai_lian_icon_svg",
        ("LLM", "EMBEDDING", "STT", "TTS", "IMAGE", "TTI", "RERANKER", "TTV", "ITV"),
    )
    .register(
        "model_anthropic_provider",
        "anthropic_model_provider",
        "AnthropicModelProvider",
        "Anthropic",
        "anthropic_icon_svg",
        ("LLM", "IMAGE"),
    )
    .register(
        "model_siliconCloud_provider",
        "siliconCloud_model_provider",
        "SiliconCloudModelProvider",
        "SILICONFLOW",
        "siliconCloud_icon_svg",
        ("LLM", "EMBEDDING", "STT", "TTS", "IMAGE", "TTI", "RERANKER"),
    )
    .register(
        "model_regolo_provider",
        "regolo_model_provider",
        "RegoloModelProvider",
        "Regolo",
        "regolo_icon_svg",
        ("LLM", "EMBEDDING", "TTI"),
    )
    .register(
        "model_minimax_provider",
        "minimax_model_provider",
        "MiniMaxModelProvider",
        "MiniMax",
        "minimax_icon_svg",
        ("LLM", "TTS", "TTI", "TTV", "ITV"),
    )
    .register(
        "model_ainestra_provider",
        "ainestra_model_provider",
        "AinestraModelProvider",
        "Ainestra Cloud",
        "ainestra_icon_svg",
        ("LLM", "IMAGE", "TTI", "TTV"),
    )
)
