"""Metrics on a tiny known example: confusion matrix, three NR treatments, prevalence adjustment."""

from __future__ import annotations

import pytest

from app.eval.metrics import (
    Prediction,
    compute_report,
    confusion_matrix,
    cost_per_1k,
    percentile,
    precision_at_prevalence,
    treatment_metrics,
)


def preds() -> list[Prediction]:
    # fraud: 2 VIOLATING, 1 NR, 1 ALLOWED ; legit: 1 VIOLATING, 1 NR, 4 ALLOWED ; + 1 FAILED legit
    rows = [
        (True, "VIOLATING"),
        (True, "VIOLATING"),
        (True, "NEEDS_REVIEW"),
        (True, "ALLOWED"),
        (False, "VIOLATING"),
        (False, "NEEDS_REVIEW"),
        (False, "ALLOWED"),
        (False, "ALLOWED"),
        (False, "ALLOWED"),
        (False, "ALLOWED"),
    ]
    out = [
        Prediction(
            job_id=str(i),
            gold=g,
            label=lbl,
            cost_usd=0.001 * (2 if g else 1),
            latency_ms=1000 * (i + 1),
        )
        for i, (g, lbl) in enumerate(rows)
    ]
    out.append(Prediction(job_id="f", gold=False, label=None, status="FAILED"))
    return out


def test_confusion_matrix_counts_nr_and_failed():
    cm = confusion_matrix(preds())
    assert cm["fraud"] == {"VIOLATING": 2, "NEEDS_REVIEW": 1, "ALLOWED": 1}
    assert cm["legit"] == {"VIOLATING": 1, "NEEDS_REVIEW": 1, "ALLOWED": 4}
    assert cm["failed"] == {"fraud": 0, "legit": 1}


def test_nr_as_positive_headline():
    m = treatment_metrics(confusion_matrix(preds()), "nr_positive")
    assert (m["tp"], m["fp"], m["fn"]) == (3, 2, 1)
    assert m["precision"] == pytest.approx(0.6)
    assert m["recall"] == pytest.approx(0.75)
    assert m["f1"] == pytest.approx(2 * 0.6 * 0.75 / 1.35, abs=1e-4)


def test_nr_as_negative():
    m = treatment_metrics(confusion_matrix(preds()), "nr_negative")
    assert (m["tp"], m["fp"], m["fn"]) == (2, 1, 2)
    assert m["precision"] == pytest.approx(2 / 3, abs=1e-4)
    assert m["recall"] == pytest.approx(0.5)


def test_nr_excluded():
    m = treatment_metrics(confusion_matrix(preds()), "nr_excluded")
    assert (m["tp"], m["fp"], m["fn"]) == (2, 1, 1)


def test_precision_at_prevalence():
    # TPR 0.75, FPR 2/6: at 4.8% prevalence precision collapses
    assert precision_at_prevalence(0.75, 2 / 6, 0.048) == pytest.approx(
        0.75 * 0.048 / (0.75 * 0.048 + (2 / 6) * 0.952), abs=1e-4
    )
    assert precision_at_prevalence(1.0, 0.0) == 1.0


def test_cost_reweighting_to_prevalence():
    p = preds()
    assert cost_per_1k(p) == pytest.approx(1000 * (4 * 0.002 + 6 * 0.001) / 10)
    assert cost_per_1k(p, 0.048) == pytest.approx(1000 * (0.048 * 0.002 + 0.952 * 0.001))


def test_percentile_nearest_rank():
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 50) == 5
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10
    assert percentile([], 50) is None


def test_report_has_all_views():
    report = compute_report(preds())
    assert set(report["metrics"]) == {"nr_positive", "nr_negative", "nr_excluded"}
    assert report["headline_treatment"] == "nr_positive"
    assert report["failed"] == 1
    assert report["nr_rate"] == pytest.approx(2 / 10)
    assert "accuracy" not in report


def test_pending_is_neither_decision_nor_failure():
    rows = preds() + [Prediction(job_id="p", gold=True, label=None, status="PENDING")]
    report = compute_report(rows)
    assert report["pending"] == 1
    assert report["failed"] == 1  # only the real FAILED row
    assert report["n"] == len(preds())
