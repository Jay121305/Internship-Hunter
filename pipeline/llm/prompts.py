"""Prompt templates for reasoning tasks."""

from __future__ import annotations

import json
from typing import Any


SYSTEM_NO_HALLUCINATION = (
    "You are a careful company outreach analyst. Use only the evidence provided. "
    "Do not invent facts. If evidence is missing or weak, use Unknown and lower confidence."
)


def _json_block(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def classification_prompt(payload: dict[str, Any]) -> str:
    """Prompt for company category, filter, and signal extraction."""

    return f"""
TASK: COMPANY_CLASSIFICATION
Classify the company into exactly one allowed category:
Product Based, SaaS Startup, AI Startup, Data Based Company, IT Services, Non Tech, Recruitment Agency.

Primary filtering rules:
- Filter recruitment agencies, staffing firms, BPO/KPOs, non-tech companies, sales-only firms, and generic HR consultancies.
- Do not filter merely because evidence is incomplete; use Unknown for missing hiring signals.

Evidence payload:
{_json_block(payload)}

Return JSON only with allowed labels. Unknown is acceptable for uncertain signals.
""".strip()


def resume_match_prompt(payload: dict[str, Any]) -> str:
    """Prompt for resume matching."""

    return f"""
TASK: RESUME_MATCH
Pick the best resume version from exactly one of: SDE, AI-ML, Data, Unknown.
Suggested mapping:
- Product Based and SaaS Startup: SDE
- AI Startup: AI-ML
- Data Based Company: Data
- IT Services: SDE or Data depending on evidence
- Non Tech and Recruitment Agency: Unknown

Use only this context:
{_json_block(payload)}

Return JSON only.
""".strip()


def score_prompt(payload: dict[str, Any]) -> str:
    """Prompt for score normalization."""

    return f"""
TASK: SCORE_NORMALIZATION
Compute component scores from 0 to 100 using only the provided evidence and classifications.
Weights are:
- Internship Availability: 40%
- Relevance to Resume: 25%
- Remote/Hybrid: 15%
- Company Reputation: 10%
- Freshers Hired Previously: 10%

Unknown should receive a lower but nonzero score. No evidence should not become a strong score.

Context:
{_json_block(payload)}

Return JSON only.
""".strip()


def email_prompt(payload: dict[str, Any]) -> str:
    """Prompt for personalized cold email generation."""

    return f"""
TASK: EMAIL_GENERATION
Write a concise cold outreach email for an internship/fresher opportunity.
Rules:
- Do not claim the company is hiring unless the evidence says so.
- Mention the resume match naturally.
- Keep it under 170 words.
- Use a professional, warm tone.
- If HR name is unknown, use a neutral greeting.

Context:
{_json_block(payload)}

Return JSON only.
""".strip()
