"""OpenAI-compatible chat completions provider."""

from __future__ import annotations

import json
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from pipeline.config import LLMSettings
from pipeline.llm.base import LLMClient, LLMError, ProviderAuthError


class OpenAICompatibleClient(LLMClient):
    """Adapter for OpenAI-compatible providers including NVIDIA NIM, Groq, Together, and Azure."""

    def __init__(self, settings: LLMSettings, provider_name: str = "openai-compatible"):
        if not settings.api_key:
            raise ProviderAuthError("LLM_API_KEY is required for configured provider")
        if not settings.base_url:
            raise ProviderAuthError("LLM_BASE_URL is required for configured provider")
        if not settings.model:
            raise ProviderAuthError("LLM_MODEL is required for configured provider")
        self.settings = settings
        self.provider_name = provider_name

    def generate_text(self, prompt: str, system: str | None = None, temperature: float = 0.2) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, Any] = {
            "model": self.settings.model,
            "messages": messages,
            "temperature": temperature,
        }
        response = self._post_with_retries(payload)
        try:
            return response["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected chat completions response: {response}") from exc

    def _endpoint(self) -> str:
        base = self.settings.base_url.rstrip("/")
        path = self.settings.completions_path or "/chat/completions"
        if path.startswith("http://") or path.startswith("https://"):
            endpoint = path
        else:
            endpoint = base + "/" + path.lstrip("/")
        if self.settings.api_version and "api-version=" not in endpoint:
            separator = "&" if "?" in endpoint else "?"
            endpoint = f"{endpoint}{separator}api-version={self.settings.api_version}"
        return endpoint

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.provider_name in {"azure", "azure-openai"}:
            headers["api-key"] = self.settings.api_key
        else:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        return headers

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
        raise LLMError(f"LLM request failed after retries: {last_error}") from last_error

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            import httpx  # type: ignore[import-not-found]

            with httpx.Client(timeout=self.settings.timeout_seconds) as client:
                response = client.post(self._endpoint(), headers=self._headers(), json=payload)
                response.raise_for_status()
                return response.json()
        except ImportError:
            request = Request(
                self._endpoint(),
                data=json.dumps(payload).encode("utf-8"),
                headers=self._headers(),
                method="POST",
            )
            try:
                with urlopen(request, timeout=self.settings.timeout_seconds) as response:  # nosec B310
                    return json.loads(response.read().decode("utf-8"))
            except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
                raise LLMError(str(exc)) from exc
