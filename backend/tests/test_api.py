"""API end to end against Postgres, with eager Celery and the offline `fake` profile."""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
API = "/api/v1"

SCAM = {
    "title": "Payment Processing Agent (remote)",
    "company_profile": "",
    "description": "To complete your application send your bank account details and a copy of your ID to #EMAIL_1a2b3c#. Earn $900 per week.",
    "requirements": "No experience needed.",
    "benefits": "",
    "has_company_logo": False,
}
CLEAN = {
    "title": "Junior Accountant",
    "company_profile": "Northwind Traders is a family-owned food distributor founded in 1987.",
    "description": "Reconcile invoices, prepare monthly reports and support the audit.",
    "requirements": "Degree in accounting.",
    "benefits": "Health insurance and pension.",
    "has_company_logo": True,
    "salary_range": "45000-52000",
}
MLM = {
    "title": "Independent Wellness Ambassador",
    "company_profile": "Vita Life sells nutrition products through independent distributors.",
    "description": "Build your downline and earn residual income on every distributor you recruit. Purchase the starter pack to begin.",
    "requirements": "Motivated self-starters.",
    "benefits": "Flexible hours.",
    "has_company_logo": True,
}


def add_dev_postings(postings: dict[str, dict]) -> None:
    from app.core.db import session_scope
    from app.services.posting_service import upsert_posting

    with session_scope() as session:
        for job_id, fields in postings.items():
            upsert_posting(
                session, {"job_id": job_id, **fields}, split="dev", gold=False, source="test"
            )


def test_health(client):
    body = client.get(f"{API}/health").json()
    assert body["db"] == "ok"


def test_submit_single_wait_returns_agent_result(client):
    response = client.post(
        f"{API}/postings", params={"wait": "true"}, json={"job_id": "live-1", **SCAM}
    )
    assert response.status_code == 200
    result = response.json()
    assert result["job_id"] == "live-1"
    assert result["label"] == "VIOLATING"
    assert result["policy_version"] == "v1"
    for key in ("policy_sections", "evidence", "rationale", "confidence"):
        assert key in result
    posting_text = " ".join(str(v) for v in SCAM.values())
    for quote in result["evidence"]:
        assert quote in posting_text
    label_id = client.get(f"{API}/postings/live-1").json()["current_label_id"]
    label = client.get(f"{API}/labels/{label_id}").json()
    assert label["label_status"] == "DONE" and label["trace_id"]


def test_submit_without_wait_returns_202(client):
    response = client.post(f"{API}/postings", json=CLEAN)
    assert response.status_code == 202
    assert response.json()["label_url"].startswith("/api/v1/labels/")


def test_eval_ids_are_refused(client):
    eval_id = (REPO_ROOT / "data" / "eval_ids.txt").read_text().split()[0]
    assert client.post(f"{API}/postings", json={"job_id": eval_id, **CLEAN}).status_code == 409
    assert client.post(f"{API}/postings/batch", json={"job_ids": [eval_id]}).status_code == 409


def test_batch_and_idempotent_resubmit(client):
    add_dev_postings({f"d{i}": CLEAN for i in range(5)} | {"d-scam": SCAM})
    ids = [f"d{i}" for i in range(5)] + ["d-scam"]
    run = client.post(f"{API}/postings/batch", json={"job_ids": ids}).json()
    progress = client.get(f"{API}/runs/{run['run_id']}").json()
    assert progress["status"] == "done" and progress["done"] == 6

    from sqlalchemy import func, select

    from app.core.db import new_session
    from app.models import Label

    with new_session() as session:
        before = session.scalar(select(func.count()).select_from(Label))
    again = client.post(f"{API}/postings/batch", json={"job_ids": ids}).json()
    assert client.get(f"{API}/runs/{again['run_id']}").json()["done"] == 6
    with new_session() as session:
        assert session.scalar(select(func.count()).select_from(Label)) == before  # no duplicates

    listing = client.get(f"{API}/postings", params={"label": "VIOLATING"}).json()
    assert [item["job_id"] for item in listing["items"]] == ["d-scam"]
    assert listing["counts"]["ALLOWED"] == 5
    detail = client.get(f"{API}/postings/d-scam").json()
    assert detail["current"]["label"] == "VIOLATING" and detail["history"]


def test_policy_edit_validation_preview_and_diff(client):
    draft = client.post(f"{API}/policies/recruitment-fraud/drafts", json={}).json()
    assert draft["status"] == "draft" and draft["version"] is None
    bad = draft["content"] | {
        "sections": [s | {"outcome_if_alone": "MAYBE"} for s in draft["content"]["sections"]]
    }
    response = client.put(f"{API}/policies/drafts/{draft['id']}", json={"content": bad})
    assert response.status_code == 422 and response.json()["errors"][0]["loc"][0] == "sections"

    v2_yaml = (REPO_ROOT / "policies" / "recruitment_fraud_v2.yaml").read_text(encoding="utf-8")
    updated = client.put(f"{API}/policies/drafts/{draft['id']}", json={"content": v2_yaml}).json()
    assert updated["section_ids"][-1] == "§6"
    prompt = client.get(f"{API}/policies/drafts/{draft['id']}/prompt").json()
    assert "Recruitment-based earnings" in prompt["prompt"]
    diff = client.get(
        f"{API}/policies/recruitment-fraud/diff", params={"from": "v1", "to": str(draft["id"])}
    ).json()
    assert diff["structural"]["added_sections"] == ["§6"]
    assert "+### §6" in diff["prompt_diff"]


def test_publish_v2_changes_behavior_and_relabels_scoped(client):
    add_dev_postings({"m1": MLM, "c1": CLEAN, "s1": SCAM})
    client.post(f"{API}/postings/batch", json={"job_ids": ["m1", "c1", "s1"]})
    assert (
        client.get(f"{API}/postings/m1").json()["current"]["label"] == "ALLOWED"
    )  # v1 has no MLM section

    v2_yaml = (REPO_ROOT / "policies" / "recruitment_fraud_v2.yaml").read_text(encoding="utf-8")
    draft = client.post(
        f"{API}/policies/recruitment-fraud/drafts", json={"content": v2_yaml}
    ).json()
    published = client.post(
        f"{API}/policies/drafts/{draft['id']}/publish",
        json={"change_note": "add §6", "relabel": "affected"},
    ).json()
    assert published["version"]["version"] == "v2" and published["version"]["is_active"]
    assert published["relabel_plan"]["strategy"] == "section_check"

    versions = client.get(f"{API}/policies/recruitment-fraud/versions").json()
    assert [v["version"] for v in versions if v["is_active"]] == ["v2"]

    m1 = client.get(f"{API}/postings/m1").json()
    assert m1["current"]["policy_version"] == "v2" and not m1["stale"]
    assert m1["current"]["label"] == "VIOLATING" and "§6" in m1["current"]["policy_sections"]
    c1 = client.get(f"{API}/postings/c1").json()
    assert c1["current"]["label"] == "ALLOWED" and c1["current"]["policy_version"] == "v2"
    assert "relabel section_check" in c1["current"]["rationale"]  # carried over, no full relabel

    flips = client.get(f"{API}/runs/{published['relabel_run_id']}/flips").json()
    assert flips["flip_counts"] == {"ALLOWED→VIOLATING": 1}

    # instant rollback
    client.post(f"{API}/policies/recruitment-fraud/versions/v1/activate")
    assert client.get(f"{API}/postings/m1").json()["current"]["policy_version"] == "v1"


def test_review_override(client):
    client.post(f"{API}/postings", params={"wait": "true"}, json={"job_id": "live-r", **CLEAN})
    label_id = client.get(f"{API}/postings/live-r").json()["current_label_id"]
    review = client.post(
        f"{API}/labels/{label_id}/review",
        json={"decision": "VIOLATING", "sections": ["§2"], "note": "seen before"},
    )
    assert review.status_code == 201
    assert client.get(f"{API}/postings/live-r").json()["reviews"][0]["decision"] == "VIOLATING"


def test_eval_run_and_report(client):
    from app.core.db import session_scope
    from app.services.posting_service import upsert_posting

    eval_ids = sorted((REPO_ROOT / "data" / "eval_ids.txt").read_text().split(), key=int)[:3]
    with session_scope() as session:
        for i, job_id in enumerate(eval_ids):
            upsert_posting(
                session,
                {"job_id": job_id, **(SCAM if i == 0 else CLEAN)},
                split="eval",
                gold=i == 0,
                allow_eval=True,
            )
    run = client.post(f"{API}/eval/runs", json={"model_profile": "fake", "limit": 3}).json()
    report = client.get(f"{API}/eval/runs/{run['run_id']}/report").json()
    assert report["n"] == 3 and report["meta"]["subset"] is True
    assert report["confusion_matrix"]["fraud"]["VIOLATING"] == 1
    assert set(report["metrics"]) == {"nr_positive", "nr_negative", "nr_excluded"}


@pytest.mark.parametrize("path", ["/stats", "/config", "/runs"])
def test_misc_endpoints(client, path):
    assert client.get(f"{API}{path}").status_code == 200


def test_seed_export_import_roundtrip(client, tmp_path):
    """Reviewers without API keys get real results from data/seed_labels.jsonl."""
    from sqlalchemy import func, select

    from app.core.db import new_session
    from app.models import Label, LabelingRun
    from scripts import export_seed, import_seed

    add_dev_postings({"e1": SCAM, "e2": CLEAN})
    client.post(f"{API}/postings/batch", json={"job_ids": ["e1", "e2"]})
    default = tmp_path / "default.jsonl"
    export_seed.main(default)  # scripted `fake` output is not a real result
    assert not any('"type": "label"' in line for line in default.read_text().splitlines())
    path = tmp_path / "seed_labels.jsonl"
    export_seed.main(path, include_fake=True)

    from app.core.db import get_engine

    with get_engine().begin() as conn:
        conn.exec_driver_sql("TRUNCATE reviews, labels, labeling_runs RESTART IDENTITY CASCADE")
    import_seed.main(path)
    with new_session() as session:
        assert session.scalar(select(func.count()).select_from(Label)) == 2
        assert session.scalar(select(func.count()).select_from(LabelingRun)) == 1
    assert client.get(f"{API}/postings/e1").json()["current"]["label"] == "VIOLATING"
