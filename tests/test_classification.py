from pipeline.llm.providers.fallback import FallbackLLMClient
from pipeline.models import CompanyProfile, InputContact, ResearchEvidence, SourceEvidence
from pipeline.scoring.classify import CompanyClassifier


def make_profile(snippet: str) -> CompanyProfile:
    evidence = ResearchEvidence(
        company_name="Acme AI",
        canonical_name="acme ai",
        snippets=[SourceEvidence(snippet=snippet, source_type="input_row", confidence=0.4)],
    )
    return CompanyProfile(
        company_name="Acme AI",
        canonical_name="acme ai",
        contacts=[InputContact(company_name="Acme AI")],
        evidence=evidence,
    )


def test_fallback_classifies_ai_startup():
    profile = make_profile("Acme AI is an artificial intelligence platform hiring interns and freshers remotely.")

    result = CompanyClassifier(FallbackLLMClient()).classify(profile)

    assert result.category == "AI Startup"
    assert result.filtered_out is False
    assert result.interns_hired == "Yes"
    assert result.freshers_hired == "Yes"
    assert result.remote == "Yes"


def test_fallback_filters_recruitment_agency():
    profile = make_profile("A staffing and recruitment agency focused on placement services.")

    result = CompanyClassifier(FallbackLLMClient()).classify(profile)

    assert result.category == "Recruitment Agency"
    assert result.filtered_out is True
