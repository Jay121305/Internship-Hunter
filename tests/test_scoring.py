from pipeline.config import ScoringSettings
from pipeline.models import CompanyClassification, ResumeDecision
from pipeline.scoring.score import deterministic_score, relevance_score, signal_to_score


def test_signal_to_score_unknown_lower_than_yes():
    assert signal_to_score("Yes") == 100.0
    assert signal_to_score("Unknown") == 35.0


def test_weighted_score_uses_required_formula():
    classification = CompanyClassification(
        company_name="Acme AI",
        category="AI Startup",
        filtered_out=False,
        interns_hired="Yes",
        freshers_hired="Unknown",
        remote="Yes",
        hybrid="Unknown",
        reputation_score=80,
    )
    resume = ResumeDecision(resume_match="AI-ML")

    score = deterministic_score(classification, resume, ScoringSettings())

    expected = 100 * 0.40 + 100 * 0.25 + 100 * 0.15 + 80 * 0.10 + 35 * 0.10
    assert score.final_weighted_score == round(expected, 1)


def test_relevance_penalizes_filtered_company():
    classification = CompanyClassification(
        company_name="RecruitCo",
        category="Recruitment Agency",
        filtered_out=True,
    )
    resume = ResumeDecision(resume_match="SDE")

    assert relevance_score(classification, resume) == 0.0
