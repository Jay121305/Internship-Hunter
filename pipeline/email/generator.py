"""Personalized cold email generation."""

from __future__ import annotations

import logging

from pydantic import ValidationError

from pipeline.email.templates import fallback_email_body
from pipeline.llm.base import LLMClient
from pipeline.llm.prompts import SYSTEM_NO_HALLUCINATION, email_prompt
from pipeline.llm.providers.fallback import FallbackLLMClient
from pipeline.llm.schemas import pydantic_json_schema
from pipeline.models import CompanyClassification, EmailDraft, InputContact, ResumeDecision, ScoreBreakdown, TierAssignment

LOGGER = logging.getLogger(__name__)


class EmailGenerator:
    """Generate one outreach email per contact row."""

    def __init__(self, client: LLMClient, *, allow_fallback: bool = True):
        self.client = client
        self.allow_fallback = allow_fallback
        self.fallback = FallbackLLMClient()

    def generate(
        self,
        contact: InputContact,
        classification: CompanyClassification,
        resume_decision: ResumeDecision,
        score_breakdown: ScoreBreakdown,
        tier_assignment: TierAssignment,
    ) -> EmailDraft | None:
        """Generate a personalized email, skipping filtered rows."""

        if classification.filtered_out:
            return None
        payload = {
            "company_name": contact.company_name,
            "hr_name": contact.hr_name,
            "hr_title": contact.title,
            "classification": classification.model_dump(),
            "resume_match": resume_decision.resume_match,
            "score": score_breakdown.model_dump(),
            "tier": tier_assignment.model_dump(),
            "evidence_summary": classification.evidence_summary,
            "source_urls": classification.source_urls,
        }
        prompt = email_prompt(payload)
        try:
            raw = self.client.generate_json(prompt, pydantic_json_schema(EmailDraft), system=SYSTEM_NO_HALLUCINATION)
            return EmailDraft.model_validate(raw)
        except (ValidationError, Exception) as exc:
            if not self.allow_fallback:
                raise
            LOGGER.warning("Email generation failed for %s; using fallback: %s", contact.company_name, exc)
            body = fallback_email_body(
                hr_name=contact.hr_name,
                company_name=contact.company_name,
                resume_match=resume_decision.resume_match,
                evidence_summary=classification.evidence_summary,
            )
            return EmailDraft(
                company_name=contact.company_name,
                hr_name=contact.hr_name,
                email_subject=f"Internship interest for {contact.company_name}",
                email_body=body,
                personalization_notes="Fallback template generated from available evidence.",
            )

