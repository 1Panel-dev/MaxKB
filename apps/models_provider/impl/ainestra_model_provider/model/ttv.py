# coding=utf-8
import time
import uuid
from typing import ClassVar, Dict

import requests

from common.utils.logger import maxkb_logger
from models_provider.base_model_provider import MaxKBBaseModel
from models_provider.base_ttv import BaseGenerationVideo
from models_provider.impl.ainestra_model_provider.utils import (
    DEFAULT_AINESTRA_API_BASE,
    normalize_ainestra_api_base,
)


class AinestraGenerationVideo(MaxKBBaseModel, BaseGenerationVideo):
    """Ainestra Cloud async video generation adapter (POST /v1/videos + GET /v1/videos/{id})."""

    api_key: str
    api_base: str
    model_name: str
    params: dict = {}
    max_retries: int = 3
    retry_delay: int = 5

    REQUEST_TIMEOUT: ClassVar[tuple] = (10, 60)
    MAX_POLL_ATTEMPTS: ClassVar[int] = 90
    ALLOWED_VIDEO_PARAMS: ClassVar[frozenset] = frozenset({"duration", "aspect_ratio", "resolution"})
    SUCCESS_STATUSES: ClassVar[frozenset] = frozenset({"completed", "succeeded", "success"})
    FAIL_STATUSES: ClassVar[frozenset] = frozenset({"failed", "fail", "error", "cancelled", "canceled"})
    ERROR_KEYS: ClassVar[tuple] = ("error_message", "error", "detail", "message")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.api_key = kwargs.get("api_key", "")
        self.api_base = normalize_ainestra_api_base(kwargs.get("api_base") or DEFAULT_AINESTRA_API_BASE)
        self.model_name = kwargs.get("model_name", "")
        self.params = kwargs.get("params") or {}
        self.max_retries = kwargs.get("max_retries", 3)
        self.retry_delay = kwargs.get("retry_delay", 5)

    @staticmethod
    def is_cache_model():
        return False

    @staticmethod
    def new_instance(model_type, model_name, model_credential: Dict[str, object], **model_kwargs):
        filtered = MaxKBBaseModel.filter_optional_params(model_kwargs)
        params = {}
        for key, value in filtered.items():
            if key in AinestraGenerationVideo.ALLOWED_VIDEO_PARAMS and value not in (None, ""):
                params[key] = value
        return AinestraGenerationVideo(
            model_name=model_name,
            api_key=str(model_credential.get("api_key") or "").strip(),
            api_base=normalize_ainestra_api_base(model_credential.get("api_base")),
            params=params,
        )

    def _headers(self, extra: dict | None = None) -> dict:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": "MaxKB",
        }
        if extra:
            headers.update(extra)
        return headers

    def check_auth(self):
        response = requests.get(f"{self.api_base}/models", headers=self._headers(), timeout=5)
        response.raise_for_status()
        return True

    def _request(self, method: str, url: str, **kwargs) -> dict:
        kwargs.setdefault("timeout", self.REQUEST_TIMEOUT)
        extra_headers = kwargs.pop("headers", None)
        headers = self._headers(extra_headers)
        for attempt in range(1, self.max_retries + 1):
            try:
                response = requests.request(method, url, headers=headers, **kwargs)
                response.raise_for_status()
                return response.json()
            except (
                requests.exceptions.ProxyError,
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
            ) as exc:
                if attempt < self.max_retries:
                    maxkb_logger.warning(f"Ainestra video network error ({attempt}/{self.max_retries}): {exc}")
                    time.sleep(self.retry_delay)
                else:
                    raise RuntimeError("Failed to connect to Ainestra Cloud video API after retries") from exc
            except requests.exceptions.HTTPError as exc:
                detail = exc.response.text if exc.response is not None else str(exc)
                raise RuntimeError(f"Ainestra Cloud video request failed: {detail}") from exc
        raise RuntimeError("Failed to connect to Ainestra Cloud video API after retries")

    @staticmethod
    def _extract_video_url(data: dict) -> str:
        if not isinstance(data, dict):
            return ""
        for key in ("video_url", "url", "download_url"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        for container_key in ("output", "result", "task"):
            nested = data.get(container_key)
            if isinstance(nested, dict):
                for key in ("video_url", "url", "download_url"):
                    val = nested.get(key)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
        items = data.get("data")
        if isinstance(items, list) and items:
            first = items[0]
            if isinstance(first, dict):
                for key in ("video_url", "url"):
                    val = first.get(key)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
        return ""

    @staticmethod
    def _extract_error(data: dict) -> str:
        for container in (data, data.get("task") if isinstance(data, dict) else None):
            if not isinstance(container, dict):
                continue
            for key in AinestraGenerationVideo.ERROR_KEYS:
                val = container.get(key)
                if isinstance(val, dict) and val.get("message"):
                    return str(val["message"])
                if val:
                    return str(val)
        return "Unknown video generation error"

    def generate_video(self, prompt, negative_prompt=None, first_frame_url=None, last_frame_url=None, **kwargs):
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "duration": int(self.params.get("duration", 5)),
            "aspect_ratio": self.params.get("aspect_ratio", "16:9"),
            "resolution": self.params.get("resolution", "720p"),
        }
        if first_frame_url:
            payload["image_url"] = first_frame_url

        submit_headers = {
            "Content-Type": "application/json",
            "Idempotency-Key": str(uuid.uuid4()),
        }
        submitted = self._request("POST", f"{self.api_base}/videos", headers=submit_headers, json=payload)

        direct_url = self._extract_video_url(submitted)
        if direct_url:
            return direct_url

        task_id = str(submitted.get("id") or submitted.get("task_id") or "").strip()
        if not task_id:
            raise RuntimeError("Ainestra Cloud video API did not return a task id")

        status_url = f"{self.api_base}/videos/{task_id}"
        for attempt in range(1, self.MAX_POLL_ATTEMPTS + 1):
            polled = self._request("GET", status_url)
            task = polled.get("task") if isinstance(polled.get("task"), dict) else polled
            status = str(task.get("status") or "").strip().lower()
            maxkb_logger.info(f"Ainestra video task {task_id} status ({attempt}/{self.MAX_POLL_ATTEMPTS}): {status}")

            if status in self.SUCCESS_STATUSES:
                video_url = self._extract_video_url(polled)
                if not video_url:
                    raise RuntimeError(f"Ainestra video task {task_id} succeeded without a video URL")
                return video_url
            if status in self.FAIL_STATUSES:
                raise RuntimeError(f"Ainestra video generation failed: {self._extract_error(polled)}")
            time.sleep(self.retry_delay)

        raise RuntimeError(f"Ainestra video task {task_id} timed out after {self.MAX_POLL_ATTEMPTS} polls")
