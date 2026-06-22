"""Rate limiting wrapper for LLM clients."""

from __future__ import annotations

import threading
import time
from typing import Any

from pipeline.llm.base import LLMClient


class RateLimitedLLMClient(LLMClient):
    """Throttle calls to any LLM client implementation."""

    def __init__(self, delegate: LLMClient, min_interval_seconds: float):
        self.delegate = delegate
        self.min_interval_seconds = max(0.0, min_interval_seconds)
        self._lock = threading.Lock()
        self._last_call = 0.0

    def _wait(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        with self._lock:
            now = time.monotonic()
            wait_for = self.min_interval_seconds - (now - self._last_call)
            if wait_for > 0:
                time.sleep(wait_for)
            self._last_call = time.monotonic()

    def generate_text(self, prompt: str, system: str | None = None, temperature: float = 0.2) -> str:
        """Generate text after observing the rate limit."""

        self._wait()
        return self.delegate.generate_text(prompt, system=system, temperature=temperature)

    def generate_json(self, prompt: str, schema: dict, system: str | None = None) -> dict[str, Any]:
        """Generate JSON after observing the rate limit."""

        self._wait()
        return self.delegate.generate_json(prompt, schema=schema, system=system)
