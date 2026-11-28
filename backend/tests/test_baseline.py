"""Baseline classifier: dev-only training, valid probabilities, never a labeler."""

from __future__ import annotations

import json

import joblib
import pandas as pd
import pytest

from app.agent import pipeline
from app.agent.fake_llm import FakeLLM
from app.baseline.predict import load_bundle, make_scorer
from app.baseline.train import LeakageError, build_training_frame, train


def synthetic_frame(n: int = 120) -> pd.DataFrame:
    rows = []
    for i in range(n):
        fraud = i % 4 == 0
        rows.append(
            {
                "job_id": str(i + 1),
                "title": "Data entry from home, earn fast" if fraud else "Senior accountant",
                "company_profile": "" if fraud else "Acme builds software for clinics.",
                "description": "Send your bank details to #EMAIL_abc123#"
                if fraud
                else "Prepare monthly reports.",
                "requirements": "",
                "benefits": "",
                "salary_range": "",
                "telecommuting": "1" if fraud else "0",
                "has_company_logo": "0" if fraud else "1",
                "has_questions": "0",
                "fraudulent": "1" if fraud else "0",
            }
        )
    return pd.DataFrame(rows)


def test_training_frame_excludes_eval_ids():
    df = synthetic_frame()
    frame = build_training_frame(df, {"1", "2", "3"})
    assert not set(frame["job_id"]) & {"1", "2", "3"}


@pytest.fixture(scope="module")
def eval_like_ids() -> set[str]:
    return {"1", "5", "9", "2"}


@pytest.fixture(scope="module")
def bundle(eval_like_ids):
    return train(
        synthetic_frame(), eval_ids=eval_like_ids, c_grid=(1.0,), folds=3, log=lambda *_: None
    )


@pytest.fixture(scope="module")
def bundle_path(bundle, tmp_path_factory):
    path = tmp_path_factory.mktemp("artifacts") / "baseline.joblib"
    joblib.dump(bundle, path)
    return path


def test_trained_bundle_excludes_eval_ids(bundle, eval_like_ids):
    from app.baseline.train import ids_hash

    expected = [str(i + 1) for i in range(120) if str(i + 1) not in eval_like_ids]
    assert bundle["n_train"] == len(expected)
    assert bundle["train_ids_sha256"] == ids_hash(expected)


def test_leakage_error_is_an_assertion():
    assert issubclass(LeakageError, AssertionError)


def test_artifact_loads_and_returns_probability(bundle_path, make_posting):
    bundle = load_bundle(bundle_path)
    assert {"pipeline", "sklearn_version", "train_ids_sha256", "p_escalate", "p_operating"} <= set(
        bundle
    )
    score = make_scorer(bundle)
    p = score(make_posting())
    assert 0.0 <= p <= 1.0


def test_baseline_never_reaches_label(policy_v1, profiles, pipeline_cfg, make_posting, pricing):
    """A baseline screaming 'fraud' escalates, but the label still comes from the LLM."""
    posting = make_posting("b1")
    llm = FakeLLM(pricing=pricing)  # heuristic: finds nothing in this clean posting
    result = pipeline.label(
        posting, policy_v1, profiles["fake"], llm, pipeline_cfg, baseline=lambda _p: 0.999
    )
    assert result.baseline_p == pytest.approx(0.999)
    assert result.escalation_reason == "baseline_disagrees"
    assert result.label == "ALLOWED"  # the LLM's (tier-2) answer, not the classifier's
    assert result.confidence != pytest.approx(0.999)
    baseline_step = next(s for s in result.trace if s.name == "agent.baseline")
    assert "routing only" in baseline_step.output_summary
    assert "0.999" not in json.dumps([r.model_dump() for r in result.section_results])
