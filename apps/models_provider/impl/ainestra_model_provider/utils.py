# coding=utf-8
from urllib.parse import urlparse, urlunparse

DEFAULT_AINESTRA_API_BASE = "https://api.ainestracloud.com/v1"

_ENDPOINT_SUFFIXES = (
    "/chat/completions",
    "/responses",
    "/messages",
    "/images/generations",
    "/videos/estimate",
    "/videos",
    "/models",
)


def normalize_ainestra_api_base(api_base: str | None) -> str:
    """Normalize an Ainestra Cloud base URL to an OpenAI-compatible root.

    - Empty or whitespace-only values default to ``https://api.ainestracloud.com/v1``.
    - Pasted endpoint suffixes (such as ``/v1/chat/completions`` or ``/v1/videos``)
      are trimmed back to the API root.
    - Bare host URLs (without a path) receive ``/v1``.
    - Custom paths (such as multi-group slugs or proxy paths) are preserved.
    """
    raw = str(api_base or "").strip()
    if not raw:
        return DEFAULT_AINESTRA_API_BASE

    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return raw.rstrip("/")

    path = parsed.path.rstrip("/")
    lower_path = path.lower()
    for suffix in _ENDPOINT_SUFFIXES:
        if lower_path.endswith(suffix):
            path = path[: len(path) - len(suffix)].rstrip("/")
            break

    if not path:
        path = "/v1"

    return urlunparse((parsed.scheme, parsed.netloc, path, "", "", ""))


def is_valid_http_url(api_base: str | None) -> bool:
    raw = str(api_base or "").strip()
    if not raw:
        return False
    parsed = urlparse(raw)
    return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)


def strip_route_slug(model_id: str) -> str:
    """Strip an optional single multi-group route slug prefix (``<slug>/<model>``)."""
    clean = str(model_id or "").strip()
    if "/" in clean:
        _, tail = clean.split("/", 1)
        if tail.strip():
            return tail.strip()
    return clean
