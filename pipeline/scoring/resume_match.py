"""Resume matching rules and LLM-assisted matching."""

from __future__ import annotations

import logging
from pathlib import Path

from pydantic import ValidationError

from pipeline.llm.base import LLMClient
from pipeline.llm.prompts import SYSTEM_NO_HALLUCINATION, resume_match_prompt
from pipeline.llm.providers.fallback import FallbackLLMClient
from pipeline.llm.schemas import pydantic_json_schema
from pipeline.models import CompanyClassification, ResearchEvidence, ResumeDecision

LOGGER = logging.getLogger(__name__)


def load_resume_context(resumes_dir: str | Path | None) -> dict[str, str]:
    """Load short text snippets from the three resume versions."""

    if not resumes_dir:
        return {}
    root = Path(resumes_dir)
    if not root.exists():
        raise FileNotFoundError(f"Resume directory not found: {root}")
    mapping: dict[str, str] = {}
    for path in root.iterdir():
        if not path.is_file():
            continue
        lower = path.name.lower()
        if path.suffix.lower() not in {".txt", ".md", ".pdf"}:
            continue
        key = ""
        if "sde" in lower or "software" in lower:
            key = "SDE"
        elif "ai" in lower or "ml" in lower or "machine" in lower:
            key = "AI-ML"
        elif "data" in lower or "de" in lower or "analytics" in lower:
            key = "Data"
        if not key:
            continue
        if path.suffix.lower() == ".pdf":
            mapping[key] = f"PDF resume file available: {path.name}"
        else:
            mapping[key] = path.read_text(encoding="utf-8", errors="replace")[:2500]
    return mapping


class ResumeMatcher:
    """Pick the best resume version for a company."""

    def __init__(self, client: LLMClient, resume_context: dict[str, str] | None = None, *, allow_fallback: bool = True):
        self.client = client
        self.resume_context = resume_context or {}
        self.allow_fallback = allow_fallback
        self.fallback = FallbackLLMClient()

    def match(self, classification: CompanyClassification, evidence: ResearchEvidence) -> ResumeDecision:
        """Return the best resume decision."""

        if classification.filtered_out:
            return ResumeDecision(resume_match="Unknown", reason="Filtered companies do not receive a resume match.")
        if _is_fallback_client(self.client):
            return deterministic_resume_match(classification, evidence.evidence_text())
        payload = {
            "company_name": classification.company_name,
            "classification": classification.model_dump(),
            "evidence_summary": classification.evidence_summary,
            "evidence_text": evidence.evidence_text(),
            "resume_context": self.resume_context,
        }
        prompt = resume_match_prompt(payload)
        try:
            raw = self.client.generate_json(prompt, pydantic_json_schema(ResumeDecision), system=SYSTEM_NO_HALLUCINATION)
            return ResumeDecision.model_validate(raw)
        except (ValidationError, Exception) as exc:
            if not self.allow_fallback:
                raise
            LOGGER.warning("Resume match failed for %s; using deterministic fallback: %s", classification.company_name, exc)
            return deterministic_resume_match(classification, evidence.evidence_text())


def deterministic_resume_match(classification: CompanyClassification, evidence_text: str = "") -> ResumeDecision:
    """Rule-only resume mapping, useful for tests."""

    if classification.filtered_out or classification.category in {"Non Tech", "Recruitment Agency"}:
        return ResumeDecision(resume_match="Unknown", reason="Filtered category.")
    if classification.category == "AI Startup":
        return ResumeDecision(resume_match="AI-ML", reason="AI Startup maps to AI/ML resume.")
    if classification.category == "Data Based Company":
        return ResumeDecision(resume_match="Data", reason="Data company maps to Data resume.")
    if classification.category == "IT Services" and any(term in evidence_text.lower() for term in ("data", "analytics", "bi", "warehouse")):
        return ResumeDecision(resume_match="Data", reason="IT Services evidence emphasizes data work.")
    return ResumeDecision(resume_match="SDE", reason="Software/product/service fit maps to SDE resume.")



def _is_fallback_client(client: LLMClient) -> bool:
    """Return True for fallback clients, including rate-limited wrappers."""

    return isinstance(client, FallbackLLMClient) or isinstance(getattr(client, "delegate", None), FallbackLLMClient)

