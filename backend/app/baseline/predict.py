"""Load the baseline artifact and score postings. The score is a ROUTER SIGNAL: it is stored
as labels.baseline_p and may trigger escalation, but it is never written to `label`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import joblib

from app.agent.types import Posting
from app.baseline.features import build_frame


def load_bundle(path: Path) -> dict:
    bundle = joblib.load(path)
    if "pipeline" not in bundle:
        raise ValueError(f"{path} is not a baseline bundle")
    return bundle


def score_rows(bundle: dict, rows: list[dict]) -> list[float]:
    return [float(p) for p in bundle["pipeline"].predict_proba(build_frame(rows))[:, 1]]


def make_scorer(bundle: dict) -> Callable[[Posting], float]:
    def score(posting: Posting) -> float:
        return score_rows(bundle, [posting.model_dump()])[0]

    return score
