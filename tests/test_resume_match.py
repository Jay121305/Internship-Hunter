from pipeline.llm.providers.fallback import FallbackLLMClient
from pipeline.models import CompanyClassification, ResearchEvidence, SourceEvidence
from pipeline.scoring.resume_match import ResumeMatcher, deterministic_resume_match


def test_deterministic_resume_match_uses_category_before_resume_context():
    classification = CompanyClassification(
        company_name="DataSprout",
        category="Data Based Company",
        filtered_out=False,
        evidence_summary="Data engineering and analytics platform.",
    )

    assert deterministic_resume_match(classification).resume_match == "Data"


def test_fallback_resume_match_ignores_other_resume_samples():
    classification = CompanyClassification(
        company_name="CloudShip",
        category="SaaS Startup",
        filtered_out=False,
        evidence_summary="B2B SaaS cloud platform hiring software interns.",
    )
    evidence = ResearchEvidence(
        company_name="CloudShip",
        canonical_name="cloudship",
        snippets=[SourceEvidence(snippet="B2B SaaS cloud platform hiring software interns.")],
    )
    matcher = ResumeMatcher(
        FallbackLLMClient(),
        resume_context={
            "SDE": "software backend APIs",
            "AI-ML": "machine learning LLM AI",
            "Data": "analytics ETL SQL",
        },
    )

    assert matcher.match(classification, evidence).resume_match == "SDE"
