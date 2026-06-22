"""Anthropic Messages API provider."""

from __future__ import annotations

import time
from typing import Any

from pipeline.config import LLMSettings
from pipeline.llm.base import LLMClient, LLMError, ProviderAuthError


class AnthropicClient(LLMClient):
    """Adapter for Anthropic's Messages API."""

    def __init__(self, settings: LLMSettings):
        if not settings.api_key:
            raise ProviderAuthError("LLM_API_KEY is required for Anthropic")
        if not settings.model:
            raise ProviderAuthError("LLM_MODEL is required for Anthropic")
        self.settings = settings

    def generate_text(self, prompt: str, system: str | None = None, temperature: float = 0.2) -> str:
        payload: dict[str, Any] = {
            "model": self.settings.model,
            "max_tokens": 2048,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            payload["system"] = system
        response = self._post_with_retries(payload)
        try:
            parts = response["content"]
            return "".join(part.get("text", "") for part in parts if part.get("type") == "text")
        except (KeyError, TypeError) as exc:
            raise LLMError(f"Unexpected Anthropic response: {response}") from exc

    def _post_with_retries(self, payload: dict[str, Any]) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(max(self.settings.max_retries, 1)):
            try:
                return self._post(payload)
            except Exception as exc:
                last_error = exc
                if attempt + 1 >= max(self.settings.max_retries, 1):
                    break
                time.sleep(min(2**attempt, 8))
        raise LLMError(f"Anthropic request failed after retries: {last_error}") from last_error

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            import httpx  # type: ignore[import-not-found]
        except ImportError as exc:
            raise LLMError("httpx is required for Anthropic provider") from exc
        base_url = self.settings.base_url.rstrip("/") or "https://api.anthropic.com/v1"
        endpoint = f"{base_url}/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.settings.api_key,
            "anthropic-version": self.settings.api_version or "2023-06-01",
        }
        with httpx.Client(timeout=self.settings.timeout_seconds) as client:
            response = client.post(endpoint, headers=headers, json=payload)
            response.raise_for_status()
            return response.json()
