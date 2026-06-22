"""Text normalization helpers."""

from __future__ import annotations

import re
import unicodedata

LEGAL_SUFFIX_RE = re.compile(
    r"\b(private\s+limited|pvt\.?\s*ltd\.?|limited|ltd\.?|inc\.?|llc|corp\.?|corporation|"
    r"technologies|technology|solutions|systems|services)\b",
    re.IGNORECASE,
)


def normalize_whitespace(value: str) -> str:
    """Collapse whitespace and trim the string."""

    return re.sub(r"\s+", " ", value or "").strip()


def slugify_company_name(value: str) -> str:
    """Return a canonical key suitable for dedupe and cache lookup."""

    normalized = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode("ascii")
    normalized = normalized.lower()
    normalized = LEGAL_SUFFIX_RE.sub(" ", normalized)
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    normalized = normalize_whitespace(normalized)
    return normalized


def sentence_case(value: str) -> str:
    """Make compact text human-readable without changing acronyms too aggressively."""

    value = normalize_whitespace(value)
    if not value:
        return value
    return value[0].upper() + value[1:]


def truncate(value: str, max_chars: int) -> str:
    """Trim long text to a stable character limit."""

    value = normalize_whitespace(value)
    if len(value) <= max_chars:
        return value
    return value[: max_chars - 3].rstrip() + "..."
