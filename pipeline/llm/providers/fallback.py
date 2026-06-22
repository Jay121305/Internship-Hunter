"""Deterministic offline LLM provider used for dry runs and tests."""

from __future__ import annotations

import re
from typing import Any

from pipeline.constants import FILTER_KEYWORDS
from pipeline.llm.base import LLMClient


class FallbackLLMClient(LLMClient):
    """Rule-based provider with the same interface as real LLM adapters."""

    def generate_text(self, prompt: str, system: str | None = None, temperature: float = 0.2) -> str:
        return "{}"

    def generate_json(self, prompt: str, schema: dict, system: str | None = None) -> dict[str, Any]:
        full_lower = prompt.lower()
        context_lower = _context_text(prompt).lower()
        if "task: resume_match" in full_lower:
            return self._resume_match(context_lower)
        if "task: score_normalization" in full_lower:
            return self._score(context_lower)
        if "task: email_generation" in full_lower:
            return self._email(prompt)
        return self._classification(prompt)

    def _classification(self, prompt: str) -> dict[str, Any]:
        lower = _context_text(prompt).lower()
        category = "IT Services"
        filtered = False
        reason = ""
        for filtered_category, keywords in FILTER_KEYWORDS.items():
            if any(keyword in lower for keyword in keywords):
                category = filtered_category
                filtered = True
                reason = f"Evidence contains {filtered_category.lower()} filtering signals."
                break
        if not filtered:
            if any(term in lower for term in ("artificial intelligence", "machine learning", "gen ai", "llm", "ai platform")):
                category = "AI Startup"
            elif any(term in lower for term in ("data engineering", "data analytics", "analytics platform", "warehouse", "business intelligence")):
                category = "Data Based Company"
            elif any(term in lower for term in ("saas", "subscription", "crm", "cloud platform", "b2b software")):
                category = "SaaS Startup"
            elif any(term in lower for term in ("product company", "product based", "developer platform", "api platform", "consumer app")):
                category = "Product Based"
            elif any(term in lower for term in ("software services", "consulting", "outsourcing", "it services")):
                category = "IT Services"
            elif not any(term in lower for term in ("software", "developer", "data", "ai", "cloud", "platform", "technology", "tech")):
                category = "Non Tech"
                filtered = True
                reason = "No reliable tech focus was found in the evidence."
        interns = _signal(lower, yes_terms=("internship", "interns", "intern program", "summer intern"), no_terms=("no interns",))
        freshers = _signal(lower, yes_terms=("fresher", "freshers", "graduate", "entry level", "campus hire"), no_terms=("no freshers",))
        remote = _signal(lower, yes_terms=("remote", "work from home", "distributed"), no_terms=("onsite only",))
        hybrid = _signal(lower, yes_terms=("hybrid",), no_terms=("no hybrid",))
        reputation = 65.0
        if any(term in lower for term in ("well funded", "series", "global", "fortune", "public company", "500+ employees")):
            reputation = 78.0
        if category in {"Recruitment Agency", "Non Tech"}:
            reputation = min(reputation, 35.0)
        return {
            "company_name": _extract_company_name(prompt),
            "category": category,
            "filtered_out": filtered,
            "filter_reason": reason,
            "interns_hired": interns,
            "freshers_hired": freshers,
            "remote": remote,
            "hybrid": hybrid,
            "reputation_score": reputation,
            "evidence_summary": _summary_from_prompt(prompt),
            "source_urls": _extract_urls(prompt),
        }

    def _resume_match(self, lower: str) -> dict[str, Any]:
        category = _extract_json_string(lower, "category").lower()
        if category in {"recruitment agency", "non tech"}:
            return {"resume_match": "Unknown", "reason": "Filtered category does not need a resume match."}
        if category == "ai startup":
            return {"resume_match": "AI-ML", "reason": "AI Startup maps best to the AI/ML resume."}
        if category == "data based company":
            return {"resume_match": "Data", "reason": "Data company maps best to the Data resume."}
        if category in {"product based", "saas startup"}:
            return {"resume_match": "SDE", "reason": "Product and SaaS companies map best to the SDE resume."}
        if category == "it services":
            if any(term in lower for term in ("data engineering", "analytics", "warehouse", "business intelligence")):
                return {"resume_match": "Data", "reason": "IT Services evidence emphasizes data work."}
            return {"resume_match": "SDE", "reason": "IT Services evidence maps best to the SDE resume."}
        if "ai startup" in lower or "machine learning" in lower or "artificial intelligence" in lower:
            return {"resume_match": "AI-ML", "reason": "AI/ML evidence is the strongest fit."}
        if "data based company" in lower or "data engineering" in lower or "analytics" in lower:
            return {"resume_match": "Data", "reason": "Data or analytics evidence is the strongest fit."}
        return {"resume_match": "SDE", "reason": "Software/product/service evidence maps best to SDE."}

    def _score(self, lower: str) -> dict[str, Any]:
        internship = _score_signal(lower, "interns_hired")
        fresher = _score_signal(lower, "freshers_hired")
        remote = 35.0
        if '"remote": "yes"' in lower or '"remote":"yes"' in lower:
            remote = 100.0
        elif '"hybrid": "yes"' in lower or '"hybrid":"yes"' in lower:
            remote = 80.0
        elif '"remote": "partial"' in lower or '"hybrid": "partial"' in lower:
            remote = 65.0
        relevance = 80.0
        if '"resume_match": "unknown"' in lower:
            relevance = 0.0
        reputation = _extract_number_after(lower, "reputation_score", default=60.0)
        final = round(internship * 0.40 + relevance * 0.25 + remote * 0.15 + reputation * 0.10 + fresher * 0.10, 1)
        return {
            "internship_availability_score": internship,
            "relevance_score": relevance,
            "remote_hybrid_score": remote,
            "reputation_score": reputation,
            "fresher_score": fresher,
            "final_weighted_score": final,
            "rationale": "Deterministic fallback score based only on classified evidence fields.",
        }

    def _email(self, prompt: str) -> dict[str, Any]:
        company = _extract_company_name(prompt)
        hr_name = _extract_json_string(prompt, "hr_name") or ""
        resume = _extract_json_string(prompt, "resume_match") or "SDE"
        greeting = f"Hi {hr_name}," if hr_name else "Hello,"
        subject = f"Internship interest for {company}"
        body = (
            f"{greeting}\n\n"
            f"I am reaching out to explore internship or fresher opportunities at {company}. "
            f"Based on the available public/input evidence, the {resume} version of my resume appears most relevant. "
            "I would be glad to contribute to engineering work, learn quickly, and share projects that match your team's focus.\n\n"
            "Would you be open to reviewing my resume or pointing me to the right hiring contact?\n\n"
            "Best regards,\n"
            "Jay"
        )
        return {
            "company_name": company,
            "hr_name": hr_name,
            "email_subject": subject,
            "email_body": body,
            "personalization_notes": "Generated from available evidence without asserting active hiring.",
        }


def _signal(lower: str, *, yes_terms: tuple[str, ...], no_terms: tuple[str, ...]) -> str:
    if any(term in lower for term in no_terms):
        return "No"
    if any(term in lower for term in yes_terms):
        return "Yes"
    return "Unknown"


def _score_signal(lower: str, field: str) -> float:
    yes_pattern = f'"{field}": "yes"'
    no_pattern = f'"{field}": "no"'
    partial_pattern = f'"{field}": "partial"'
    if yes_pattern in lower or yes_pattern.replace(": ", ":") in lower:
        return 100.0
    if partial_pattern in lower or partial_pattern.replace(": ", ":") in lower:
        return 65.0
    if no_pattern in lower or no_pattern.replace(": ", ":") in lower:
        return 0.0
    return 35.0


def _extract_number_after(text: str, key: str, *, default: float) -> float:
    match = re.search(rf'"{re.escape(key)}"\s*:\s*([0-9]+(?:\.[0-9]+)?)', text)
    if not match:
        return default
    return max(0.0, min(100.0, float(match.group(1))))


def _extract_json_string(text: str, key: str) -> str:
    match = re.search(rf'"{re.escape(key)}"\s*:\s*"([^"]*)"', text)
    return match.group(1) if match else ""


def _extract_company_name(text: str) -> str:
    return _extract_json_string(text, "company_name") or "the company"


def _extract_urls(text: str) -> list[str]:
    urls = re.findall(r"https?://[^\s\"\\]+", text)
    return sorted(set(url.rstrip(".,)") for url in urls))


def _summary_from_prompt(prompt: str) -> str:
    compact = " ".join(prompt.split())
    marker = "Evidence payload:"
    if marker in compact:
        compact = compact.split(marker, 1)[-1]
    return compact[:450]


def _context_text(prompt: str) -> str:
    lower = prompt.lower()
    markers = ("evidence payload:", "use only this context:", "context:")
    start = 0
    for marker in markers:
        idx = lower.find(marker)
        if idx >= 0:
            start = idx + len(marker)
            break
    end = len(prompt)
    for marker in ("return json only", "return json"):
        idx = lower.find(marker, start)
        if idx >= 0:
            end = idx
            break
    return prompt[start:end]

