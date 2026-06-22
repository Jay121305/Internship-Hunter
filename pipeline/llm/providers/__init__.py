"""LLM provider factory."""

from __future__ import annotations

import logging

from pipeline.config import LLMSettings
from pipeline.llm.base import LLMClient, ProviderAuthError
from pipeline.llm.providers.anthropic import AnthropicClient
from pipeline.llm.rate_limit import RateLimitedLLMClient
from pipeline.llm.providers.fallback import FallbackLLMClient
from pipeline.llm.providers.openai_compatible import OpenAICompatibleClient

LOGGER = logging.getLogger(__name__)


def create_llm_client(settings: LLMSettings) -> LLMClient:
    """Create an LLM client from provider settings."""

    provider = (settings.provider or "fallback").strip().lower()
    if provider in {"fallback", "offline", "heuristic", "none"}:
        return _with_rate_limit(FallbackLLMClient(), settings)
    try:
        if provider in {
            "openai",
            "openai-compatible",
            "compatible",
            "nvidia",
            "nim",
            "groq",
            "together",
            "azure",
            "azure-openai",
        }:
            return _with_rate_limit(OpenAICompatibleClient(settings=settings, provider_name=provider), settings)
        if provider == "anthropic":
            return _with_rate_limit(AnthropicClient(settings=settings), settings)
    except ProviderAuthError:
        if settings.allow_fallback:
            LOGGER.warning("LLM provider is not fully configured; using deterministic fallback provider.")
            return _with_rate_limit(FallbackLLMClient(), settings)
        raise
    if settings.allow_fallback:
        LOGGER.warning("Unknown LLM provider %r; using deterministic fallback provider.", provider)
        return _with_rate_limit(FallbackLLMClient(), settings)
    raise ValueError(f"Unsupported LLM provider: {settings.provider}")


def _with_rate_limit(client: LLMClient, settings: LLMSettings) -> LLMClient:
    """Apply provider-neutral LLM throttling when configured."""

    if settings.rate_limit_seconds > 0:
        return RateLimitedLLMClient(client, settings.rate_limit_seconds)
    return client
