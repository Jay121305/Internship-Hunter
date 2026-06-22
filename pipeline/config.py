"""Configuration loading from defaults, YAML/JSON files, and environment."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pipeline.constants import DEFAULT_SCORE_WEIGHTS, DEFAULT_TIER_THRESHOLDS


class LLMSettings(BaseModel):
    """Runtime LLM provider settings."""

    model_config = ConfigDict(extra="ignore")

    provider: str = "fallback"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    completions_path: str = "/chat/completions"
    api_version: str = ""
    timeout_seconds: float = 45.0
    max_retries: int = 3
    temperature: float = 0.2
    rate_limit_seconds: float = 0.0
    allow_fallback: bool = True


class ResearchSettings(BaseModel):
    """Web research and caching behavior."""

    model_config = ConfigDict(extra="ignore")

    cache_path: str = ".cache/research_cache.json"
    request_timeout_seconds: float = 12.0
    rate_limit_seconds: float = 0.5
    max_pages_per_company: int = 3
    max_retries: int = 2
    user_agent: str = "CompanyOutreachPipeline/0.1"
    fetch_web: bool = True


class ScoringSettings(BaseModel):
    """Scoring weights and tier thresholds."""

    model_config = ConfigDict(extra="ignore")

    weights: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_SCORE_WEIGHTS))
    tier_thresholds: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_TIER_THRESHOLDS))


class OutputSettings(BaseModel):
    """Export behavior."""

    model_config = ConfigDict(extra="ignore")

    freeze_header: bool = True
    autosize_columns: bool = True
    include_summary_report: bool = True


class PipelineConfig(BaseModel):
    """Top-level application configuration."""

    model_config = ConfigDict(extra="ignore")

    llm: LLMSettings = Field(default_factory=LLMSettings)
    research: ResearchSettings = Field(default_factory=ResearchSettings)
    scoring: ScoringSettings = Field(default_factory=ScoringSettings)
    output: OutputSettings = Field(default_factory=OutputSettings)


def _deep_update(base: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = _deep_update(base[key], value)
        else:
            base[key] = value
    return base


def _load_config_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        return json.loads(text)
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError("PyYAML is required to read YAML config files. Install project dependencies or use JSON.") from exc
    loaded = yaml.safe_load(text)
    return loaded or {}


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def apply_env_overrides(config: PipelineConfig) -> PipelineConfig:
    """Apply LLM_* and research overrides from the environment."""

    data = config.model_dump()
    llm = data.setdefault("llm", {})
    env_map = {
        "LLM_PROVIDER": "provider",
        "LLM_BASE_URL": "base_url",
        "LLM_API_KEY": "api_key",
        "LLM_MODEL": "model",
        "LLM_COMPLETIONS_PATH": "completions_path",
        "LLM_API_VERSION": "api_version",
    }
    for env_name, field_name in env_map.items():
        value = os.getenv(env_name)
        if value is not None:
            llm[field_name] = value
    if os.getenv("LLM_TIMEOUT_SECONDS"):
        llm["timeout_seconds"] = float(os.environ["LLM_TIMEOUT_SECONDS"])
    if os.getenv("LLM_MAX_RETRIES"):
        llm["max_retries"] = int(os.environ["LLM_MAX_RETRIES"])
    if os.getenv("LLM_TEMPERATURE"):
        llm["temperature"] = float(os.environ["LLM_TEMPERATURE"])
    if os.getenv("LLM_RATE_LIMIT_SECONDS"):
        llm["rate_limit_seconds"] = float(os.environ["LLM_RATE_LIMIT_SECONDS"])
    llm["allow_fallback"] = _env_bool("LLM_ALLOW_FALLBACK", bool(llm.get("allow_fallback", True)))

    research = data.setdefault("research", {})
    if os.getenv("RESEARCH_CACHE_PATH"):
        research["cache_path"] = os.environ["RESEARCH_CACHE_PATH"]
    if os.getenv("RESEARCH_FETCH_WEB"):
        research["fetch_web"] = _env_bool("RESEARCH_FETCH_WEB", bool(research.get("fetch_web", True)))
    if os.getenv("RESEARCH_MAX_RETRIES"):
        research["max_retries"] = int(os.environ["RESEARCH_MAX_RETRIES"])

    return PipelineConfig.model_validate(data)


def load_config(path: str | Path | None = None, *, overrides: dict[str, Any] | None = None) -> PipelineConfig:
    """Load config from defaults, optional file, environment, then explicit overrides."""

    data = PipelineConfig().model_dump()
    if path:
        data = _deep_update(data, _load_config_file(Path(path)))
    config = apply_env_overrides(PipelineConfig.model_validate(data))
    if overrides:
        data = _deep_update(config.model_dump(), overrides)
        return PipelineConfig.model_validate(data)
    return config


def load_dotenv_if_available(dotenv_path: str | Path | None = None) -> None:
    """Load a .env file, using python-dotenv when available and a small parser otherwise."""

    try:
        from dotenv import load_dotenv  # type: ignore[import-not-found]
    except ImportError:
        _load_dotenv_fallback(Path(dotenv_path) if dotenv_path else Path(".env"))
        return
    load_dotenv(dotenv_path=dotenv_path)


def _load_dotenv_fallback(path: Path) -> None:
    """Minimal KEY=VALUE .env loader for bundled runtimes without python-dotenv."""

    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value



