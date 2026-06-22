"""Base LLM client interface and JSON handling."""

from __future__ import annotations

import json
import logging
import re
from abc import ABC, abstractmethod
from typing import Any

LOGGER = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Base LLM exception."""


class ProviderAuthError(LLMError):
    """Raised when provider configuration is missing or rejected."""


class InvalidLLMJSONError(LLMError):
    """Raised when an LLM response cannot be parsed as JSON."""


class LLMClient(ABC):
    """Unified model interface used by the pipeline."""

    @abstractmethod
    def generate_text(self, prompt: str, system: str | None = None, temperature: float = 0.2) -> str:
        """Generate plain text from a prompt."""

    def generate_json(self, prompt: str, schema: dict, system: str | None = None) -> dict[str, Any]:
        """Generate and parse a JSON object, with robust extraction for non-strict providers."""

        schema_text = json.dumps(schema, ensure_ascii=False)
        full_prompt = (
            f"{prompt}\n\nReturn JSON only. It must conform to this JSON Schema:\n{schema_text}"
        )
        raw = self.generate_text(full_prompt, system=system, temperature=0.0)
        return extract_json_object(raw)


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract the first valid JSON object from a response."""

    text = (text or "").strip()
    if not text:
        raise InvalidLLMJSONError("LLM returned an empty response")
    candidates = [text]
    fenced = re.findall(r"```(?:json)?\s*(.*?)```", text, flags=re.IGNORECASE | re.DOTALL)
    candidates.extend(item.strip() for item in fenced)
    balanced = _first_balanced_json_object(text)
    if balanced:
        candidates.append(balanced)

    errors: list[str] = []
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
            errors.append("parsed JSON was not an object")
        except json.JSONDecodeError as exc:
            errors.append(str(exc))
    LOGGER.debug("Failed JSON candidates: %s", errors)
    raise InvalidLLMJSONError("Could not extract a valid JSON object from LLM response")


def _first_balanced_json_object(text: str) -> str:
    start = text.find("{")
    if start < 0:
        return ""
    depth = 0
    in_string = False
    escaped = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : idx + 1]
    return ""
