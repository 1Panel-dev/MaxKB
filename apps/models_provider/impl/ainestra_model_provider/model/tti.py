# coding=utf-8
from typing import ClassVar, Dict

from openai import OpenAI

from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.ainestra_model_provider.utils import normalize_ainestra_api_base
from models_provider.impl.base_tti import BaseTextToImage


class AinestraTextToImage(MaxKBBaseModel, BaseTextToImage):
    api_base: str
    api_key: str
    model: str
    params: dict = {}

    ALLOWED_IMAGE_PARAMS: ClassVar[frozenset] = frozenset({"size", "quality", "n", "style", "background"})

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.api_key = kwargs.get("api_key", "")
        self.api_base = kwargs.get("api_base", "")
        self.model = kwargs.get("model", "")
        self.params = kwargs.get("params") or {}

    @staticmethod
    def is_cache_model():
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        filtered = MaxKBBaseModel.filter_optional_params(model_kwargs)
        params = {"size": "1024x1024", "quality": "standard", "n": 1}
        for key, value in filtered.items():
            if key in AinestraTextToImage.ALLOWED_IMAGE_PARAMS and value not in (None, ""):
                params[key] = value
        return AinestraTextToImage(
            model=model_name,
            api_base=normalize_ainestra_api_base(model_credential.get("api_base")),
            api_key=str(model_credential.get("api_key") or "").strip(),
            params=params,
        )

    def check_auth(self):
        client = OpenAI(
            api_key=self.api_key,
            base_url=self.api_base,
            timeout=5.0,
            max_retries=0,
            default_headers={"User-Agent": "MaxKB"},
        )
        client.models.with_raw_response.list()
        return True

    def generate_image(self, prompt: str, negative_prompt: str = None):
        client = OpenAI(
            api_key=self.api_key,
            base_url=self.api_base,
            default_headers={"User-Agent": "MaxKB"},
        )
        res = client.images.generate(model=self.model, prompt=prompt, **self.params)
        file_urls = []
        for item in res.data or []:
            if getattr(item, "url", None):
                file_urls.append(item.url)
            elif getattr(item, "b64_json", None):
                file_urls.append(f"data:image/png;base64,{item.b64_json}")
        return file_urls
