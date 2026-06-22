"""Deterministic email templates used by fallback generation."""

from __future__ import annotations


def fallback_email_body(*, hr_name: str, company_name: str, resume_match: str, evidence_summary: str) -> str:
    """Create a concise, evidence-safe cold email body."""

    greeting = f"Hi {hr_name}," if hr_name else "Hello,"
    context = ""
    if evidence_summary:
        context = f" I noticed that {evidence_summary[:180].rstrip()}."
    return (
        f"{greeting}\n\n"
        f"I am reaching out to explore internship or fresher opportunities at {company_name}.{context} "
        f"The {resume_match} version of my resume looks like the closest match for the work described in the available evidence.\n\n"
        "I would be grateful if you could review my profile or point me to the right hiring contact.\n\n"
        "Best regards,\n"
        "Jay"
    )
