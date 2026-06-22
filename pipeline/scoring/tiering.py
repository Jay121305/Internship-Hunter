"""Tier assignment logic."""

from __future__ import annotations

from pipeline.config import ScoringSettings
from pipeline.models import ScoreBreakdown, TierAssignment


def assign_tier(score: ScoreBreakdown, settings: ScoringSettings, *, filtered: bool = False) -> TierAssignment:
    """Assign Tier 1, Tier 2, Tier 3, or Filtered using configurable thresholds."""

    if filtered:
        return TierAssignment(tier="Filtered", reason="Excluded before scoring.")
    thresholds = settings.tier_thresholds
    tier1 = thresholds.get("tier1", 75.0)
    tier2 = thresholds.get("tier2", 50.0)
    value = score.final_weighted_score
    if value >= tier1:
        return TierAssignment(tier="Tier 1", reason=f"Score {value:.1f} is at or above Tier 1 threshold {tier1:.1f}.")
    if value >= tier2:
        return TierAssignment(tier="Tier 2", reason=f"Score {value:.1f} is at or above Tier 2 threshold {tier2:.1f}.")
    return TierAssignment(tier="Tier 3", reason=f"Score {value:.1f} is below Tier 2 threshold {tier2:.1f}.")
