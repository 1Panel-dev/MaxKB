# coding=utf-8
from typing import Dict

from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.base_ttv import BaseGenerationVideo
from models_provider.impl.imagineart_model_provider.model.client import DEFAULT_API_BASE, ImagineArtClient


class ImagineArtGenerationVideo(MaxKBBaseModel, BaseGenerationVideo):
    """Text-to-video (happy-wan) and first/last-frame video (happy-wan-frames)."""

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
        return ImagineArtGenerationVideo(
            model_name=model_name,
            api_key=model_credential.get("api_key"),
            api_base=model_credential.get("api_base"),
            params=params,
        )

    def check_auth(self):
        return ImagineArtClient(self.api_key, self.api_base).check_auth()

    def generate_video(self, prompt: str, negative_prompt: str = None, first_frame_url=None, last_frame_url=None):
        model_input = {"prompt": prompt}
        # Frame fields exist only on the frames model; sending them to the
        # text-to-video model would be an unknown-field error.
        if first_frame_url:
            model_input["image_url"] = first_frame_url
            if last_frame_url:
                model_input["end_image_url"] = last_frame_url
        for key in ("aspect_ratio", "resolution"):
            if self.params.get(key):
                model_input[key] = self.params[key]
        if self.params.get("duration"):
            model_input["duration"] = int(self.params["duration"])
        if self.params.get("generate_audio"):
            model_input["generate_audio"] = True
        client = ImagineArtClient(self.api_key, self.api_base)
        urls = client.generate("video", self.model_name, model_input, timeout_seconds=900)
        return urls[0]
