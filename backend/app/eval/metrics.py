"""Evaluation metrics (pure functions over predictions).

Positive class = gold fraudulent / predicted VIOLATING. NEEDS_REVIEW (NR) is counted
explicitly in a 2x3 confusion matrix and scored three ways (assumption A1):
  * nr_positive (HEADLINE): NR goes to a human queue, so it counts as "flagged".
  * nr_negative: what the system would enforce on its own.
  * nr_excluded: precision/recall on decided items only, plus NR rate (coverage view).
Accuracy is deliberately not reported: at 4.8% prevalence it is meaningless.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

LABELS = ("VIOLATING", "NEEDS_REVIEW", "ALLOWED")
PRODUCTION_PREVALENCE = 0.048
TREATMENTS = ("nr_positive", "nr_negative", "nr_excluded")


@dataclass
class Prediction:
    job_id: str
    gold: bool
    label: str | None  # None when status == FAILED
    status: str = "DONE"
    confidence: float | None = None
    cost_usd: float = 0.0
    latency_ms: int | None = None
    queue_ms: int | None = None
    tier_used: int | None = None
    tier1_label: str | None = None
    escalation_reason: str | None = None
    baseline_p: float | None = None
    policy_sections: list[str] = field(default_factory=list)
    section_results: list[dict] = field(default_factory=list)
    output_tokens: int = 0
    input_tokens: int = 0


# --------------------------------------------------------------------------- core


def confusion_matrix(preds: list[Prediction]) -> dict:
    matrix = {"fraud": dict.fromkeys(LABELS, 0), "legit": dict.fromkeys(LABELS, 0)}
    failed = {"fraud": 0, "legit": 0}
    for p in preds:
        row = "fraud" if p.gold else "legit"
        if p.status == "PENDING":
            continue  # still running: neither a decision nor a failure
        if p.status != "DONE" or p.label is None:
            failed[row] += 1
        else:
            matrix[row][p.label] += 1
    return {**matrix, "failed": failed}


def prf(tp: int, fp: int, fn: int) -> dict:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "tp": tp,
        "fp": fp,
        "fn": fn,
    }


def precision_at_prevalence(
    tpr: float, fpr: float, prevalence: float = PRODUCTION_PREVALENCE
) -> float:
    """Precision the same classifier would have at production prevalence."""
    denominator = tpr * prevalence + fpr * (1 - prevalence)
    return round(tpr * prevalence / denominator, 4) if denominator else 0.0


def treatment_metrics(cm: dict, treatment: str, prevalence: float = PRODUCTION_PREVALENCE) -> dict:
    fraud, legit = cm["fraud"], cm["legit"]
    if treatment == "nr_positive":
        tp, fn = fraud["VIOLATING"] + fraud["NEEDS_REVIEW"], fraud["ALLOWED"]
        fp, tn = legit["VIOLATING"] + legit["NEEDS_REVIEW"], legit["ALLOWED"]
    elif treatment == "nr_negative":
        tp, fn = fraud["VIOLATING"], fraud["NEEDS_REVIEW"] + fraud["ALLOWED"]
        fp, tn = legit["VIOLATING"], legit["NEEDS_REVIEW"] + legit["ALLOWED"]
    elif treatment == "nr_excluded":
        tp, fn = fraud["VIOLATING"], fraud["ALLOWED"]
        fp, tn = legit["VIOLATING"], legit["ALLOWED"]
    else:
        raise ValueError(treatment)
    result = prf(tp, fp, fn)
    tpr = tp / (tp + fn) if tp + fn else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    result.update(
        {
            "tn": tn,
            "fpr": round(fpr, 4),
            "precision_at_prod_prevalence": precision_at_prevalence(tpr, fpr, prevalence),
        }
    )
    return result


def nr_rate(cm: dict) -> float:
    decided = sum(cm["fraud"].values()) + sum(cm["legit"].values())
    nr = cm["fraud"]["NEEDS_REVIEW"] + cm["legit"]["NEEDS_REVIEW"]
    return round(nr / decided, 4) if decided else 0.0


def percentile(values: list[float], q: float) -> float | None:
    """Nearest-rank percentile (q in [0, 100])."""
    clean = sorted(v for v in values if v is not None)
    if not clean:
        return None
    rank = max(1, math.ceil(q / 100 * len(clean)))
    return float(clean[rank - 1])


# --------------------------------------------------------------------------- cost, latency, tiers


def cost_per_1k(preds: list[Prediction], prevalence: float | None = None) -> float:
    """Mean cost per posting x 1000. With `prevalence`, reweight the per-class means so the
    number reflects production traffic (escalation rates differ by class)."""
    done = [p for p in preds if p.status == "DONE"]
    if not done:
        return 0.0
    if prevalence is None:
        return round(1000 * sum(p.cost_usd for p in done) / len(done), 4)
    fraud = [p.cost_usd for p in done if p.gold]
    legit = [p.cost_usd for p in done if not p.gold]
    mean_fraud = sum(fraud) / len(fraud) if fraud else 0.0
    mean_legit = sum(legit) / len(legit) if legit else 0.0
    return round(1000 * (prevalence * mean_fraud + (1 - prevalence) * mean_legit), 4)


def latency_stats(preds: list[Prediction]) -> dict:
    agent = [p.latency_ms for p in preds if p.latency_ms is not None]
    end_to_end = [
        (p.latency_ms or 0) + (p.queue_ms or 0) for p in preds if p.latency_ms is not None
    ]
    return {
        "agent_p50_ms": percentile(agent, 50),
        "agent_p95_ms": percentile(agent, 95),
        "e2e_p50_ms": percentile(end_to_end, 50),
        "e2e_p95_ms": percentile(end_to_end, 95),
    }


def tokens_per_second(preds: list[Prediction]) -> float | None:
    rates = [
        p.output_tokens / (p.latency_ms / 1000) for p in preds if p.latency_ms and p.output_tokens
    ]
    return round(sum(rates) / len(rates), 2) if rates else None


def tier_usage(preds: list[Prediction]) -> dict:
    done = [p for p in preds if p.status == "DONE" and p.tier_used is not None]
    cascaded = [p for p in done if p.tier1_label is not None]
    escalated = [p for p in cascaded if p.tier_used == 2]
    agree = [p for p in escalated if p.tier1_label == p.label]
    reasons = Counter(p.escalation_reason for p in escalated if p.escalation_reason)
    return {
        "escalation_rate": round(len(escalated) / len(cascaded), 4) if cascaded else None,
        "tier1_tier2_agreement": round(len(agree) / len(escalated), 4) if escalated else None,
        "escalation_reasons": dict(reasons.most_common()),
        "tier_counts": dict(Counter(p.tier_used for p in done)),
    }


def evidence_quality(preds: list[Prediction]) -> dict:
    match_types: Counter[str] = Counter()
    dropped = downgraded = match_sections = 0
    for p in preds:
        for r in p.section_results:
            for span in r.get("spans", []):
                match_types[span.get("match_type", "?")] += 1
            dropped += len(r.get("dropped_quotes", []))
            if r.get("downgraded"):
                downgraded += 1
            if r.get("status") == "MATCH" or r.get("downgraded"):
                match_sections += 1
    verified = sum(match_types.values())
    total_quotes = verified + dropped
    return {
        "quotes_total": total_quotes,
        "exact": match_types.get("exact", 0),
        "normalized": match_types.get("normalized", 0),
        "fuzzy": match_types.get("fuzzy", 0),
        "dropped": dropped,
        "pct_exact": round(match_types.get("exact", 0) / total_quotes, 4) if total_quotes else None,
        "pct_dropped": round(dropped / total_quotes, 4) if total_quotes else None,
        "match_sections": match_sections,
        "downgraded_sections": downgraded,
        "pct_match_downgraded": round(downgraded / match_sections, 4) if match_sections else None,
    }


def calibration_table(
    preds: list[Prediction], edges: tuple[float, ...] = (0.0, 0.5, 0.7, 0.85, 1.0001)
) -> list[dict]:
    """Confidence bucket vs. how often the label agrees with gold (NR counted as flagged)."""
    rows = []
    for low, high in zip(edges, edges[1:], strict=False):
        bucket = [
            p
            for p in preds
            if p.status == "DONE" and p.confidence is not None and low <= p.confidence < high
        ]
        agree = [p for p in bucket if (p.label in ("VIOLATING", "NEEDS_REVIEW")) == p.gold]
        flagged = [p for p in bucket if p.label == "VIOLATING"]
        rows.append(
            {
                "bucket": f"[{low:.2f}, {min(high, 1.0):.2f}{']' if high > 1 else ')'}",
                "n": len(bucket),
                "agreement_with_gold": round(len(agree) / len(bucket), 4) if bucket else None,
                "violating_n": len(flagged),
                "violating_precision": round(sum(p.gold for p in flagged) / len(flagged), 4)
                if flagged
                else None,
            }
        )
    return rows


def gold_policy_gap(preds: list[Prediction], baseline_threshold: float | None) -> dict:
    """Gold-fraud items where the agent said ALLOWED with every section NO_MATCH: fraud the
    written policy does not cover. Cross-checked with the baseline classifier."""
    gap = [
        p
        for p in preds
        if p.gold
        and p.label == "ALLOWED"
        and all(r.get("status") == "NO_MATCH" for r in p.section_results)
    ]
    caught = (
        [p for p in gap if p.baseline_p is not None and p.baseline_p >= baseline_threshold]
        if baseline_threshold is not None
        else []
    )
    return {"count": len(gap), "baseline_flags": len(caught), "job_ids": [p.job_id for p in gap]}


def compute_report(
    preds: list[Prediction],
    prevalence: float = PRODUCTION_PREVALENCE,
    baseline_threshold: float | None = None,
) -> dict:
    pending = sum(p.status == "PENDING" for p in preds)
    preds = [p for p in preds if p.status != "PENDING"]
    cm = confusion_matrix(preds)
    return {
        "n": len(preds),
        "pending": pending,
        "n_fraud": sum(p.gold for p in preds),
        "n_legit": sum(not p.gold for p in preds),
        "confusion_matrix": cm,
        "failed": cm["failed"]["fraud"] + cm["failed"]["legit"],
        "headline_treatment": "nr_positive",
        "metrics": {t: treatment_metrics(cm, t, prevalence) for t in TREATMENTS},
        "nr_rate": nr_rate(cm),
        "cost_per_1k_eval_mix": cost_per_1k(preds),
        "cost_per_1k_at_prevalence": cost_per_1k(preds, prevalence),
        "prevalence": prevalence,
        "latency": latency_stats(preds),
        "tokens_per_second": tokens_per_second(preds),
        "tiers": tier_usage(preds),
        "evidence": evidence_quality(preds),
        "calibration": calibration_table(preds),
        "gold_policy_gap": gold_policy_gap(preds, baseline_threshold),
    }


# --------------------------------------------------------------------------- baseline classifier


def baseline_report(
    gold: list[bool],
    probabilities: list[float],
    threshold: float,
    prevalence: float = PRODUCTION_PREVALENCE,
) -> dict:
    from sklearn.metrics import average_precision_score

    tp = sum(1 for g, p in zip(gold, probabilities, strict=True) if g and p >= threshold)
    fp = sum(1 for g, p in zip(gold, probabilities, strict=True) if not g and p >= threshold)
    fn = sum(1 for g, p in zip(gold, probabilities, strict=True) if g and p < threshold)
    tn = len(gold) - tp - fp - fn
    result = prf(tp, fp, fn)
    tpr = tp / (tp + fn) if tp + fn else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    result.update(
        {
            "tn": tn,
            "threshold": threshold,
            "pr_auc": round(float(average_precision_score(gold, probabilities)), 4),
            "precision_at_prod_prevalence": precision_at_prevalence(tpr, fpr, prevalence),
        }
    )
    return result
