"""Shared constants for company classification, scoring, and exports."""

from __future__ import annotations

CATEGORIES = (
    "Product Based",
    "SaaS Startup",
    "AI Startup",
    "Data Based Company",
    "IT Services",
    "Non Tech",
    "Recruitment Agency",
)

FILTERED_CATEGORIES = {
    "Recruitment Agency",
    "Non Tech",
}

FILTER_KEYWORDS = {
    "Recruitment Agency": (
        "recruitment",
        "recruiter",
        "staffing",
        "talent acquisition agency",
        "placement",
        "manpower",
        "headhunting",
        "hr consultancy",
    ),
    "Non Tech": (
        "bpo",
        "kpo",
        "call center",
        "telecalling",
        "sales-only",
        "sales only",
        "retail",
        "restaurant",
        "real estate",
        "insurance sales",
        "non-tech",
        "non tech",
    ),
}

RESUME_LABELS = ("SDE", "AI-ML", "Data", "Unknown")

SIGNAL_VALUES = ("Yes", "No", "Partial", "Unknown")

DEFAULT_SCORE_WEIGHTS = {
    "internship_availability": 0.40,
    "relevance": 0.25,
    "remote_hybrid": 0.15,
    "reputation": 0.10,
    "fresher": 0.10,
}

DEFAULT_TIER_THRESHOLDS = {
    "tier1": 75.0,
    "tier2": 50.0,
}

EXPORT_COLUMNS = [
    "Company Name",
    "HR Name",
    "HR Email",
    "Title",
    "Category",
    "Filtered Out?",
    "Filter Reason",
    "Hires Interns?",
    "Hires Freshers?",
    "Remote?",
    "Hybrid?",
    "Company Reputation Score",
    "Resume Match",
    "Internship Availability Score",
    "Relevance Score",
    "Remote/Hybrid Score",
    "Reputation Score",
    "Fresher Score",
    "Final Weighted Score",
    "Tier",
    "Evidence Summary",
    "Source URLs",
    "Suggested Subject Line",
    "Generated Email",
]
