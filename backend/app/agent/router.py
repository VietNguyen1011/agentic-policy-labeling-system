"""Step 7 — route: decide whether a tier-1 result escalates to tier 2.

Signals and the baseline classifier only ROUTE here; they never produce a label. The first
matching rule is returned as `escalation_reason` so escalation rate can be broken down by
reason — that breakdown is what you tune to trade cost against recall.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.agent.types import TierOutcome


@dataclass
class RouterConfig:
    escalate_below: float = 0.75
    use_signals: bool = True
    risk_threshold: float = 0.5
    use_baseline: bool = True
    p_escalate: float = 0.5


def escalation_reason(
    tier1: TierOutcome,
    tier1_confidence: float,
    risk_score: float,
    baseline_p: float | None,
    cfg: RouterConfig,
) -> str | None:
    """Return the first rule that fires, or None to stop at tier 1."""
    if tier1.label != "ALLOWED":
        return f"tier1_{tier1.label.lower()}"
    if tier1_confidence < cfg.escalate_below:
        return "low_confidence"
    if tier1.repaired or tier1.downgrades:
        return "evidence_repair"
    if cfg.use_signals and risk_score >= cfg.risk_threshold:
        return "signals_risk"
    if cfg.use_baseline and baseline_p is not None and baseline_p >= cfg.p_escalate:
        return "baseline_disagrees"
    return None
