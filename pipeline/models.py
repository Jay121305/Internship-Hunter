"""Pydantic schemas used across the pipeline."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from pipeline.constants import CATEGORIES, RESUME_LABELS

Category = Literal[
    "Product Based",
    "SaaS Startup",
    "AI Startup",
    "Data Based Company",
    "IT Services",
    "Non Tech",
    "Recruitment Agency",
]
ResumeMatch = Literal["SDE", "AI-ML", "Data", "Unknown"]
EvidenceSignal = Literal["Yes", "No", "Partial", "Unknown"]
Tier = Literal["Tier 1", "Tier 2", "Tier 3", "Filtered"]


class StrictModel(BaseModel):
    """Base class that rejects unknown keys in model outputs."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class InputContact(StrictModel):
    """Normalized HR/contact row from CSV or Excel input."""

    hr_name: str = ""
    hr_email: str = ""
    company_name: str
    title: str = ""
    linkedin: str = ""
    website: str = ""
    careers_url: str = ""
    notes: str = ""
    source_row: int | None = None

    @field_validator("company_name")
    @classmethod
    def company_name_required(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("company_name is required")
        return value


class SourceEvidence(StrictModel):
    """A concise evidence snippet and its source."""

    url: str = ""
    title: str = ""
    snippet: str
    source_type: str = "unknown"
    confidence: float = Field(default=0.4, ge=0.0, le=1.0)


class ResearchEvidence(StrictModel):
    """Raw evidence collected before LLM/classifier reasoning."""

    company_name: str
    canonical_name: str
    source_urls: list[str] = Field(default_factory=list)
    snippets: list[SourceEvidence] = Field(default_factory=list)
    industry: str = "Unknown"
    company_size: str = "Unknown"
    hiring_signals: list[str] = Field(default_factory=list)
    remote_signals: list[str] = Field(default_factory=list)
    tech_focus: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)

    def evidence_text(self, max_chars: int = 6000) -> str:
        """Return compact, source-aware text for prompts."""

        chunks: list[str] = []
        for item in self.snippets:
            source = item.url or item.source_type
            chunks.append(f"- [{item.source_type}; confidence={item.confidence:.2f}; source={source}] {item.snippet}")
        text = "\n".join(chunks)
        return text[:max_chars]


class CompanyProfile(StrictModel):
    """Company-level profile after aggregation and enrichment."""

    company_name: str
    canonical_name: str
    contacts: list[InputContact] = Field(default_factory=list)
    evidence: ResearchEvidence


class CompanyClassification(StrictModel):
    """LLM or fallback classification result."""

    company_name: str
    category: Category
    filtered_out: bool
    filter_reason: str = ""
    interns_hired: EvidenceSignal = "Unknown"
    freshers_hired: EvidenceSignal = "Unknown"
    remote: EvidenceSignal = "Unknown"
    hybrid: EvidenceSignal = "Unknown"
    reputation_score: float = Field(default=50.0, ge=0.0, le=100.0)
    evidence_summary: str = ""
    source_urls: list[str] = Field(default_factory=list)

    @field_validator("category")
    @classmethod
    def category_allowed(cls, value: str) -> str:
        if value not in CATEGORIES:
            raise ValueError(f"category must be one of {CATEGORIES}")
        return value


class ScoreBreakdown(StrictModel):
    """Component scores and weighted final score."""

    internship_availability_score: float = Field(ge=0.0, le=100.0)
    relevance_score: float = Field(ge=0.0, le=100.0)
    remote_hybrid_score: float = Field(ge=0.0, le=100.0)
    reputation_score: float = Field(ge=0.0, le=100.0)
    fresher_score: float = Field(ge=0.0, le=100.0)
    final_weighted_score: float = Field(ge=0.0, le=100.0)
    rationale: str = ""


class TierAssignment(StrictModel):
    """Tier label and short explanation."""

    tier: Tier
    reason: str = ""


class ResumeDecision(StrictModel):
    """Resume matching decision."""

    resume_match: ResumeMatch
    reason: str = ""

    @field_validator("resume_match")
    @classmethod
    def resume_allowed(cls, value: str) -> str:
        if value not in RESUME_LABELS:
            raise ValueError(f"resume_match must be one of {RESUME_LABELS}")
        return value


class EmailDraft(StrictModel):
    """Generated cold outreach email."""

    company_name: str
    hr_name: str = ""
    email_subject: str
    email_body: str
    personalization_notes: str = ""


class CompanyResult(StrictModel):
    """Final per-contact output row."""

    contact: InputContact
    classification: CompanyClassification
    resume_decision: ResumeDecision
    score_breakdown: ScoreBreakdown
    tier_assignment: TierAssignment
    email: EmailDraft | None = None
