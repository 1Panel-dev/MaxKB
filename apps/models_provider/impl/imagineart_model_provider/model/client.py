# coding=utf-8
"""ImagineArt generation client.

The API is asynchronous: submit a job, then poll its status until it
completes. Only the inputs a model declares may be sent; an unknown field
is rejected, so callers build the exact ``input`` dict per model type.
"""

import time
from typing import Dict, List

import requests

DEFAULT_API_BASE = "https://api.imagine.art/v1"
POLL_INTERVAL_SECONDS = 3
REQUEST_TIMEOUT = (10, 60)


class ImagineArtClient:
    def __init__(self, api_key: str, api_base: str = None):
        self.api_key = api_key
        self.api_base = (api_base or DEFAULT_API_BASE).rstrip("/")

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}

    @staticmethod
    def _error_message(response) -> str:
        try:
            body = response.json()
        except ValueError:
            return response.text[:200]
        if isinstance(body, dict):
            return str(body.get("message") or body.get("error") or body)
        return str(body)

    def check_auth(self) -> bool:
        # The model list is the cheapest authenticated call; an invalid key
        # is rejected there instead of at generation time.
        response = requests.get(
            f"{self.api_base}/models", params={"limit": 1}, headers=self._headers(), timeout=REQUEST_TIMEOUT
        )
        if response.status_code in (401, 403):
            raise RuntimeError("ImagineArt rejected the API key")
        if response.status_code != 200:
            raise RuntimeError(
                f"ImagineArt model list failed ({response.status_code}): {self._error_message(response)}"
            )
        return True

    def generate(self, kind: str, model: str, model_input: Dict[str, object], timeout_seconds: int) -> List[str]:
        """Submit one job and return the signed output URLs when it completes.

        ``kind`` is ``image`` or ``video`` and selects both the submit
        endpoint and the output list name in the status response.
        """
        response = requests.post(
            f"{self.api_base}/{kind}/generate",
            headers=self._headers(),
            json={"model": model, "input": model_input},
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code not in (200, 201, 202):
            raise RuntimeError(
                f"ImagineArt {kind} submit failed ({response.status_code}): {self._error_message(response)}"
            )
        job_id = (response.json().get("data") or {}).get("id")
        if not job_id:
            raise RuntimeError(f"ImagineArt {kind} submit returned no job id: {response.text[:200]}")

        deadline = time.monotonic() + timeout_seconds
        while True:
            status_response = requests.get(
                f"{self.api_base}/generations/{job_id}/status", headers=self._headers(), timeout=REQUEST_TIMEOUT
            )
            # Polls count toward the rate limit; a 429 means wait, not fail.
            if status_response.status_code != 429:
                if status_response.status_code != 200:
                    raise RuntimeError(
                        f"ImagineArt status check failed ({status_response.status_code}): "
                        f"{self._error_message(status_response)}"
                    )
                data = status_response.json().get("data") or {}
                status = data.get("status")
                if status == "completed":
                    urls = [item.get("url") for item in data.get(f"{kind}s") or [] if item.get("url")]
                    if not urls:
                        raise RuntimeError(f"ImagineArt job {job_id} completed without output URLs")
                    return urls
                if status == "failed":
                    detail = data.get("message") or data.get("error") or "no detail returned"
                    raise RuntimeError(f"ImagineArt {kind} generation failed: {detail}")
            if time.monotonic() >= deadline:
                raise RuntimeError(f"ImagineArt {kind} generation timed out after {timeout_seconds} seconds")
            time.sleep(POLL_INTERVAL_SECONDS)
