"""Policy-change demo through the public API only (proves: no code change).

1. label the demo set (data/demo_v2_ids.txt, dev split) under the active v1
2. create a draft from policies/recruitment_fraud_v2.yaml (adds §6 MLM)
3. show the structural diff and the rendered-prompt diff
4. publish v2 with relabel=affected (scoped: a single-section §6 check per posting,
   full relabel only where §6 comes back MATCH/INSUFFICIENT)
5. print the before/after table with §6 evidence

  python -m scripts.demo_policy_v2 [--api http://localhost:8000] [--profile cascade] [--reset]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]


def wait_run(client: httpx.Client, run_id: int, label: str) -> dict:
    last = None
    while True:
        run = client.get(f"/runs/{run_id}").raise_for_status().json()
        progress = (run["done"], run["failed"])
        if progress != last:
            print(
                f"   {label}: {run['done'] + run['failed']}/{run['total']} ({run['failed']} failed)"
            )
            last = progress
        if run["status"] in ("done", "failed", "cancelled"):
            return run
        time.sleep(2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--profile", default=None)
    parser.add_argument(
        "--reset", action="store_true", help="re-activate v1 first (repeat the demo)"
    )
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    client = httpx.Client(base_url=f"{args.api}/api/v1", timeout=120)
    config = client.get("/config").raise_for_status().json()
    policy_id = config["policy_id"]
    profile = args.profile or config["default_model_profile"]
    demo_ids = [
        line.strip()
        for line in (REPO_ROOT / "data" / "demo_v2_ids.txt").read_text().splitlines()
        if line.strip()
    ]

    if args.reset:
        client.post(f"/policies/{policy_id}/versions/v1/activate").raise_for_status()
        print("re-activated v1")

    active = client.get(f"/policies/{policy_id}/versions/active").raise_for_status().json()
    print(
        f"1) active policy: {active['version']} sections={active['section_ids']}; labeling {len(demo_ids)} demo postings ({profile})"
    )
    run = (
        client.post("/postings/batch", json={"job_ids": demo_ids, "model_profile": profile})
        .raise_for_status()
        .json()
    )
    wait_run(client, run["run_id"], f"{active['version']} labels")

    yaml_text = (REPO_ROOT / "policies" / "recruitment_fraud_v2.yaml").read_text(encoding="utf-8")
    draft = (
        client.post(
            f"/policies/{policy_id}/drafts",
            json={"content": yaml_text, "change_note": "Add §6 recruitment-based earnings (MLM)"},
        )
        .raise_for_status()
        .json()
    )
    print(
        f"2) draft {draft['id']} created from recruitment_fraud_v2.yaml; sections={draft['section_ids']}"
    )

    diff = (
        client.get(
            f"/policies/{policy_id}/diff",
            params={"from": active["version"], "to": str(draft["id"])},
        )
        .raise_for_status()
        .json()
    )
    print(
        f"3) structural diff: added={diff['structural']['added_sections']} changed={diff['structural']['changed_sections']}"
    )
    print("   rendered prompt diff:")
    for line in diff["prompt_diff"].splitlines():
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
            print(f"   {line}")

    published = (
        client.post(
            f"/policies/drafts/{draft['id']}/publish",
            json={
                "change_note": "Add §6 (MLM)",
                "relabel": "affected",
                "scope": "demo_v2",
                "model_profile": profile,
            },
        )
        .raise_for_status()
        .json()
    )
    plan = published["relabel_plan"]
    print(
        f"4) published {published['version']['version']} (active). relabel plan: {plan['strategy']} — {plan['reason']}"
    )
    wait_run(client, published["relabel_run_id"], "relabel")

    flips = (
        client.get(
            f"/runs/{published['relabel_run_id']}/flips",
            params={"compare_version_id": active["id"]},
        )
        .raise_for_status()
        .json()
    )
    print(
        f"\n5) before → after ({flips['done']} relabeled, cost ${flips['cost_usd']:.4f}): {flips['flip_counts'] or 'no flips'}\n"
    )
    print(f"   {'job_id':>7}  {'v1':<13} {'v2':<13} {'v2 sections':<14} title")
    flipped = {f["job_id"]: f for f in flips["flips"]}
    for job_id in demo_ids:
        detail = client.get(f"/postings/{job_id}").raise_for_status().json()
        current = detail["current"] or {}
        before = next(
            (
                h
                for h in detail["history"]
                if h["policy_version"] == active["version"] and h["status"] == "DONE"
            ),
            None,
        )
        mark = "*" if job_id in flipped else " "
        print(
            f" {mark} {job_id:>7}  {(before or {}).get('label') or '—':<13} {current.get('label') or '—':<13} "
            f"{','.join(current.get('policy_sections') or []) or '—':<14} {detail['fields']['title'][:50]}"
        )
        for span in current.get("evidence_spans") or []:
            if span["section_id"] not in ((before or {}).get("policy_sections") or []):
                print(
                    f'            {span["section_id"]} evidence ({span["field"]}): "{span["text"][:110]}"'
                )
    print(
        "\nNo code changed between steps 1 and 5: run `git status --porcelain` / `git diff --stat` to verify."
    )


if __name__ == "__main__":
    main()
