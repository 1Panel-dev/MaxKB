# coding=utf-8
import os

from django.utils.translation import gettext_lazy as _

from common.utils.common import get_file_content
from maxkb.conf import PROJECT_DIR
from models_provider.base_model_provider import (
    IModelProvider,
    ModelInfo,
    ModelInfoManage,
    ModelProvideInfo,
    ModelTypeConst,
)
from models_provider.impl.imagineart_model_provider.credential.tti import ImagineArtTextToImageCredential
from models_provider.impl.imagineart_model_provider.credential.ttv import ImagineArtVideoCredential
from models_provider.impl.imagineart_model_provider.model.tti import ImagineArtTextToImage
from models_provider.impl.imagineart_model_provider.model.ttv import ImagineArtGenerationVideo

imagineart_tti_credential = ImagineArtTextToImageCredential()
imagineart_video_credential = ImagineArtVideoCredential()

imagineart_tti_list = [
    ModelInfo("imagineart-2.0", _(""), ModelTypeConst.TTI, imagineart_tti_credential, ImagineArtTextToImage),
]
imagineart_ttv_list = [
    ModelInfo("happy-wan", _(""), ModelTypeConst.TTV, imagineart_video_credential, ImagineArtGenerationVideo),
]
imagineart_itv_list = [
    ModelInfo("happy-wan-frames", _(""), ModelTypeConst.ITV, imagineart_video_credential, ImagineArtGenerationVideo),
]

model_info_manage = (
    ModelInfoManage.builder()
    .append_model_info_list(imagineart_tti_list)
    .append_default_model_info(imagineart_tti_list[0])
    .append_model_info_list(imagineart_ttv_list)
    .append_default_model_info(imagineart_ttv_list[0])
    .append_model_info_list(imagineart_itv_list)
    .append_default_model_info(imagineart_itv_list[0])
    .build()
)


class ImagineArtModelProvider(IModelProvider):
    def get_model_info_manage(self):
        return model_info_manage

    def get_model_provide_info(self):
        return ModelProvideInfo(
            provider="model_imagineart_provider",
            name="ImagineArt",
            icon=get_file_content(
                os.path.join(
                    PROJECT_DIR,
                    "apps",
                    "models_provider",
                    "impl",
                    "imagineart_model_provider",
                    "icon",
                    "imagineart_icon_svg",
                )
            ),
        )

    def classify_dynamic_item(self, item):
        """Map the official /models ``type`` (image/video) to MaxKB types.

        Edit-only image models (a required reference image) cannot serve
        text-to-image, so they are skipped; frame-based video models are
        image-to-video. Everything else falls back to the default logic.
        """
        model_type = str(item.get("type") or "").strip().lower()
        required_inputs = {
            str(field.get("name"))
            for field in item.get("inputs") or []
            if isinstance(field, dict) and field.get("required")
        }
        if model_type == "image":
            if required_inputs & {"image_url", "image_urls"}:
                return None
            return ModelTypeConst.TTI
        if model_type == "video":
            if "image_url" in required_inputs:
                return ModelTypeConst.ITV
            return ModelTypeConst.TTV
        return super().classify_dynamic_item(item)
