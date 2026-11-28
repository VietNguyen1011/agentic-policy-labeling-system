"""Step 6 — confidence in the final label (assumption A6).

LLM self-reported confidence is poorly calibrated, so we start from it and subtract
penalties for things we can observe. RESULTS.md reports a calibration table instead of
claiming this is a probability.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.agent.types import TierOutcome


@dataclass
class ConfidenceConfig:
    penalty_quote_dropped_or_fuzzy: float = 0.15
    penalty_tier_disagreement: float = 0.20
    penalty_single_quote_violating: float = 0.10


def compute_confidence(
    outcome: TierOutcome, cfg: ConfidenceConfig, other_tier: TierOutcome | None = None
) -> tuple[float, list[str]]:
    """Return (confidence, reasons for each penalty applied)."""
    confidence = outcome.model_confidence
    reasons: list[str] = []

    if outcome.quotes_dropped or outcome.quotes_fuzzy:
        confidence -= cfg.penalty_quote_dropped_or_fuzzy
        reasons.append("quote_dropped_or_fuzzy")

    if other_tier is not None and other_tier.label != outcome.label:
        confidence -= cfg.penalty_tier_disagreement
        reasons.append("tier_disagreement")

    if outcome.label == "VIOLATING":
        decisive_quotes = sum(
            len(r.spans) for r in outcome.section_results if r.section_id in outcome.sections
        )
        if decisive_quotes == 1:
            confidence -= cfg.penalty_single_quote_violating
            reasons.append("single_quote_violating")

    return round(min(1.0, max(0.0, confidence)), 4), reasons
