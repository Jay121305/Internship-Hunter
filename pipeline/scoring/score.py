"""Weighted scoring logic."""

from __future__ import annotations

import logging

from pydantic import ValidationError

from pipeline.config import ScoringSettings
from pipeline.llm.base import LLMClient
from pipeline.llm.prompts import SYSTEM_NO_HALLUCINATION, score_prompt
from pipeline.llm.providers.fallback import FallbackLLMClient
from pipeline.llm.schemas import pydantic_json_schema
from pipeline.models import CompanyClassification, ResumeDecision, ScoreBreakdown

LOGGER = logging.getLogger(__name__)


def signal_to_score(value: str, *, unknown: float = 35.0) -> float:
    """Convert Yes/No/Partial/Unknown to a 0-100 score."""

    normalized = (value or "Unknown").lower()
    if normalized == "yes":
        return 100.0
    if normalized == "partial":
        return 65.0
    if normalized == "no":
        return 0.0
    return unknown


def relevance_score(classification: CompanyClassification, resume_decision: ResumeDecision) -> float:
    """Score how well the chosen resume matches the company category."""

    if classification.filtered_out or resume_decision.resume_match == "Unknown":
        return 0.0
    mapping = {
        "Product Based": {"SDE": 100.0, "Data": 70.0, "AI-ML": 75.0},
        "SaaS Startup": {"SDE": 100.0, "Data": 75.0, "AI-ML": 75.0},
        "AI Startup": {"AI-ML": 100.0, "SDE": 75.0, "Data": 80.0},
        "Data Based Company": {"Data": 100.0, "AI-ML": 80.0, "SDE": 70.0},
        "IT Services": {"SDE": 80.0, "Data": 80.0, "AI-ML": 70.0},
    }
    return mapping.get(classification.category, {}).get(resume_decision.resume_match, 50.0)


def remote_hybrid_score(remote: str, hybrid: str) -> float:
    """Score remote/hybrid availability signals."""

    remote_score = signal_to_score(remote, unknown=35.0)
    hybrid_score = signal_to_score(hybrid, unknown=35.0)
    return max(remote_score, hybrid_score * 0.85)


def weighted_final_score(score: ScoreBreakdown, settings: ScoringSettings) -> float:
    """Apply configured weighted formula."""

    weights = settings.weights
    total_weight = sum(weights.values()) or 1.0
    value = (
        score.internship_availability_score * weights.get("internship_availability", 0.40)
        + score.relevance_score * weights.get("relevance", 0.25)
        + score.remote_hybrid_score * weights.get("remote_hybrid", 0.15)
        + score.reputation_score * weights.get("reputation", 0.10)
        + score.fresher_score * weights.get("fresher", 0.10)
    ) / total_weight
    return round(max(0.0, min(100.0, value)), 1)


def deterministic_score(
    classification: CompanyClassification,
    resume_decision: ResumeDecision,
    settings: ScoringSettings | None = None,
) -> ScoreBreakdown:
    """Score a company from structured fields without an LLM."""

    settings = settings or ScoringSettings()
    if classification.filtered_out:
        return ScoreBreakdown(
            internship_availability_score=0.0,
            relevance_score=0.0,
            remote_hybrid_score=0.0,
            reputation_score=min(classification.reputation_score, 35.0),
            fresher_score=0.0,
            final_weighted_score=0.0,
            rationale="Company filtered out before scoring.",
        )
    score = ScoreBreakdown(
        internship_availability_score=signal_to_score(classification.interns_hired),
        relevance_score=relevance_score(classification, resume_decision),
        remote_hybrid_score=remote_hybrid_score(classification.remote, classification.hybrid),
        reputation_score=classification.reputation_score,
        fresher_score=signal_to_score(classification.freshers_hired),
        final_weighted_score=0.0,
        rationale="Deterministic weighted score from classified evidence fields.",
    )
    return score.model_copy(update={"final_weighted_score": weighted_final_score(score, settings)})


class ScoreService:
    """LLM-assisted component scoring with deterministic final weighting."""

    def __init__(self, client: LLMClient, settings: ScoringSettings, *, allow_fallback: bool = True):
        self.client = client
        self.settings = settings
        self.allow_fallback = allow_fallback
        self.fallback = FallbackLLMClient()

    def score(self, classification: CompanyClassification, resume_decision: ResumeDecision) -> ScoreBreakdown:
        """Return score breakdown, recomputing final score with local weights."""

        if classification.filtered_out:
            return ScoreBreakdown(
                internship_availability_score=0.0,
                relevance_score=0.0,
                remote_hybrid_score=0.0,
                reputation_score=min(classification.reputation_score, 35.0),
                fresher_score=0.0,
                final_weighted_score=0.0,
                rationale="Company filtered out before scoring.",
            )
        if _is_fallback_client(self.client):
            return deterministic_score(classification, resume_decision, self.settings)
        payload = {
            "classification": classification.model_dump(),
            "resume_decision": resume_decision.model_dump(),
            "weights": self.settings.weights,
        }
        prompt = score_prompt(payload)
        try:
            raw = self.client.generate_json(prompt, pydantic_json_schema(ScoreBreakdown), system=SYSTEM_NO_HALLUCINATION)
            proposed = ScoreBreakdown.model_validate(raw)
        except (ValidationError, Exception) as exc:
            if not self.allow_fallback:
                raise
            LOGGER.warning("LLM scoring failed for %s; using deterministic scoring: %s", classification.company_name, exc)
            proposed = deterministic_score(classification, resume_decision, self.settings)
        final = weighted_final_score(proposed, self.settings)
        return proposed.model_copy(update={"final_weighted_score": final})



def _is_fallback_client(client: LLMClient) -> bool:
    """Return True for fallback clients, including rate-limited wrappers."""

    return isinstance(client, FallbackLLMClient) or isinstance(getattr(client, "delegate", None), FallbackLLMClient)


