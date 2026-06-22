from pipeline.config import ScoringSettings
from pipeline.models import ScoreBreakdown
from pipeline.scoring.tiering import assign_tier


def score(value):
    return ScoreBreakdown(
        internship_availability_score=value,
        relevance_score=value,
        remote_hybrid_score=value,
        reputation_score=value,
        fresher_score=value,
        final_weighted_score=value,
    )


def test_tier_thresholds():
    settings = ScoringSettings()

    assert assign_tier(score(75), settings).tier == "Tier 1"
    assert assign_tier(score(50), settings).tier == "Tier 2"
    assert assign_tier(score(49.9), settings).tier == "Tier 3"


def test_filtered_tier():
    assert assign_tier(score(100), ScoringSettings(), filtered=True).tier == "Filtered"
