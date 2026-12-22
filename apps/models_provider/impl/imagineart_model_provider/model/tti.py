# coding=utf-8
from typing import Dict

from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.impl.base_tti import BaseTextToImage
from models_provider.impl.imagineart_model_provider.model.client import DEFAULT_API_BASE, ImagineArtClient


class ImagineArtTextToImage(MaxKBBaseModel, BaseTextToImage):
    api_key: str
    api_base: str
    model_name: str
    params: dict = {}

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.api_key = kwargs.get("api_key")
        self.api_base = kwargs.get("api_base") or DEFAULT_API_BASE
        self.model_name = kwargs.get("model_name")
        self.params = kwargs.get("params") or {}

    @staticmethod
    def is_cache_model():
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        params = {k: v for k, v in model_kwargs.items() if k not in ("model_id", "use_local", "streaming")}
        return ImagineArtTextToImage(
            model_name=model_name,
            api_key=model_credential.get("api_key"),
            api_base=model_credential.get("api_base"),
            params=params,
        )

    def check_auth(self):
        return ImagineArtClient(self.api_key, self.api_base).check_auth()

    def generate_image(self, prompt: str, negative_prompt: str = None):
        # imagineart-2.0 declares only prompt and aspect_ratio; a negative
        # prompt has nowhere to go, so it is dropped rather than sent as an
        # unknown field (which the API rejects).
        model_input = {"prompt": prompt}
        if self.params.get("aspect_ratio"):
            model_input["aspect_ratio"] = self.params["aspect_ratio"]
        client = ImagineArtClient(self.api_key, self.api_base)
        return client.generate("image", self.model_name, model_input, timeout_seconds=600)
