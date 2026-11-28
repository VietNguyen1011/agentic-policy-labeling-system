"""Hard rule 1: eval ids are never used for development (dev sample, few-shot, demo sets)."""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]


def ids(path: Path) -> set[str]:
    return (
        {line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}
        if path.exists()
        else set()
    )


EVAL_IDS = ids(REPO_ROOT / "data" / "eval_ids.txt")


def test_eval_set_is_the_fixed_400():
    assert len(EVAL_IDS) == 400


def test_dev_sample_disjoint_from_eval():
    dev = ids(REPO_ROOT / "data" / "dev_sample_ids.txt")
    assert dev, "data/dev_sample_ids.txt missing: run `make seed`"
    assert len(dev) == 300
    assert not dev & EVAL_IDS


def test_demo_set_disjoint_from_eval():
    assert not ids(REPO_ROOT / "data" / "demo_v2_ids.txt") & EVAL_IDS


def test_few_shot_examples_never_from_eval():
    for path in (REPO_ROOT / "policies").glob("*.yaml"):
        policy = yaml.safe_load(path.read_text(encoding="utf-8"))
        example_ids = {str(e["job_id"]) for e in policy.get("examples") or []}
        assert not example_ids & EVAL_IDS, f"{path.name} uses eval ids as few-shot examples"


def test_api_refuses_eval_ids_for_ad_hoc_labeling():
    from app.services.posting_service import ReservedIdError, upsert_posting

    eval_id = sorted(EVAL_IDS)[0]
    try:
        upsert_posting(None, {"job_id": eval_id, "title": "x"})  # type: ignore[arg-type]
    except ReservedIdError:
        return
    raise AssertionError("eval id accepted")
