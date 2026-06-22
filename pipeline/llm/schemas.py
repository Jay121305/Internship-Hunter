"""JSON schema helpers for LLM outputs."""

from __future__ import annotations

from typing import Type

from pydantic import BaseModel


def pydantic_json_schema(model: Type[BaseModel]) -> dict:
    """Return a JSON schema suitable for model prompts."""

    return model.model_json_schema()
