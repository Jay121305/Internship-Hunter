"""Company classification service."""

from __future__ import annotations

import logging

from pydantic import ValidationError

from pipeline.constants import FILTERED_CATEGORIES
from pipeline.llm.base import LLMClient
from pipeline.llm.prompts import SYSTEM_NO_HALLUCINATION, classification_prompt
from pipeline.llm.providers.fallback import FallbackLLMClient
from pipeline.llm.schemas import pydantic_json_schema
from pipeline.models import CompanyClassification, CompanyProfile

LOGGER = logging.getLogger(__name__)


class CompanyClassifier:
    """Classify companies from evidence without inventing facts."""

    def __init__(self, client: LLMClient, *, allow_fallback: bool = True):
        self.client = client
        self.allow_fallback = allow_fallback
        self.fallback = FallbackLLMClient()

    def classify(self, profile: CompanyProfile) -> CompanyClassification:
        """Return a validated classification for one company."""

        payload = {
            "company_name": profile.company_name,
            "canonical_name": profile.canonical_name,
            "evidence": profile.evidence.model_dump(),
            "evidence_text": profile.evidence.evidence_text(),
        }
        prompt = classification_prompt(payload)
        try:
            raw = self.client.generate_json(prompt, pydantic_json_schema(CompanyClassification), system=SYSTEM_NO_HALLUCINATION)
            result = CompanyClassification.model_validate(raw)
        except (ValidationError, Exception) as exc:
            if not self.allow_fallback:
                raise
            LOGGER.warning("Classification failed for %s; using fallback: %s", profile.company_name, exc)
            raw = self.fallback.generate_json(prompt, pydantic_json_schema(CompanyClassification), system=SYSTEM_NO_HALLUCINATION)
            result = CompanyClassification.model_validate(raw)
        return enforce_filter_rules(result)


def enforce_filter_rules(classification: CompanyClassification) -> CompanyClassification:
    """Ensure filtered categories are actually marked filtered."""

    if classification.category in FILTERED_CATEGORIES and not classification.filtered_out:
        reason = classification.filter_reason or f"{classification.category} is excluded by primary filtering rules."
        return classification.model_copy(update={"filtered_out": True, "filter_reason": reason})
    if classification.filtered_out and not classification.filter_reason:
        return classification.model_copy(update={"filter_reason": "Excluded by primary filtering rules."})
    return classification

