"""Validation and URL helpers."""

from __future__ import annotations

from urllib.parse import urlparse


def is_probably_url(value: str) -> bool:
    """Return True when a string is an http(s) URL."""

    if not value:
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def ensure_http_url(value: str) -> str:
    """Normalize a user-entered URL-like value to http(s), or return an empty string."""

    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith("www."):
        value = "https://" + value
    if not value.startswith(("http://", "https://")) and "." in value and " " not in value:
        value = "https://" + value
    return value if is_probably_url(value) else ""
