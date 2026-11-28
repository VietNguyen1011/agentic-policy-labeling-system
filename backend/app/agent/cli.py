"""Debug one posting end to end, without the API, queue or database.

    python -m app.agent.cli --job-id 1234 --profile cascade
    python -m app.agent.cli --job-id 1234 --profile fake --policy ../policies/recruitment_fraud_v2.yaml --json

Reads the posting from the dataset CSV and the policy from a YAML file, so it works on a
laptop with nothing running. Refuses eval ids (no tuning on the eval set).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.agent import pipeline
from app.agent.config import (
    llm_settings,
    load_pipeline_config,
    load_policy_yaml,
    load_pricing,
    load_profiles,
)
from app.agent.fake_llm import FakeLLM
from app.agent.llm import LiteLLMClient
from app.agent.types import AgentResult, Posting

REPO_ROOT = Path(__file__).resolve().parents[3]


def load_posting(job_id: str, csv_path: Path) -> Posting:
    import pandas as pd

    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    rows = df[df["job_id"] == job_id]
    if rows.empty:
        raise SystemExit(f"job_id {job_id} not in {csv_path}")
    record = rows.iloc[0].to_dict()
    for flag in ("telecommuting", "has_company_logo", "has_questions"):
        record[flag] = record.get(flag) == "1"
    return Posting(**{k: v for k, v in record.items() if k in Posting.model_fields})


def print_result(result: AgentResult) -> None:
    print(
        f"\n{result.job_id}: {result.status} label={result.label} sections={result.policy_sections} "
        f"confidence={result.confidence} tier={result.tier_used} escalation={result.escalation_reason}"
    )
    print(f"rationale: {result.rationale}")
    for r in result.section_results:
        quotes = " | ".join(f'"{s.text[:90]}" ({s.match_type})' for s in r.spans)
        dropped = f" dropped={len(r.dropped_quotes)}" if r.dropped_quotes else ""
        print(f"  {r.section_id:<4} {r.status:<12} {r.note[:70]}{dropped} {quotes}")
    print(
        f"usage: {result.usage.model_dump()}  latency={result.latency_ms} ms  baseline_p={result.baseline_p}"
    )
    print("\ntrace:")
    for step in result.trace:
        err = f"  ERROR {step.error}" if step.error else ""
        print(
            f"  {step.name:<24} {step.duration_ms:>6} ms  in={step.tokens_in:<6} out={step.tokens_out:<5} {step.output_summary[:90]}{err}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--profile", default="cascade")
    parser.add_argument(
        "--policy", type=Path, default=REPO_ROOT / "policies" / "recruitment_fraud_v1.yaml"
    )
    parser.add_argument(
        "--csv", type=Path, default=REPO_ROOT / "data" / "raw" / "fake_job_postings.csv"
    )
    parser.add_argument("--no-baseline", action="store_true")
    parser.add_argument("--json", action="store_true", help="print the full AgentResult JSON")
    args = parser.parse_args()

    eval_ids = set((REPO_ROOT / "data" / "eval_ids.txt").read_text().split())
    if args.job_id in eval_ids:
        raise SystemExit(
            "refusing: this job_id is in the evaluation set (no prompt tuning on eval ids)"
        )

    config_dir = REPO_ROOT / "config"
    profiles = load_profiles(config_dir / "models.yaml")
    profile = profiles[args.profile]
    pricing = load_pricing(config_dir / "pricing.yaml")
    cfg = load_pipeline_config(config_dir / "labeling.yaml")
    policy = load_policy_yaml(args.policy)
    policy.version = policy.version or args.policy.stem

    tiers = [t for t in (profile.tier1, profile.tier2) if t]
    if all(t.model.startswith("fake/") for t in tiers):
        llm = FakeLLM(pricing=pricing)
    else:
        import os

        llm = LiteLLMClient(
            pricing,
            ollama_api_base=os.environ.get("OLLAMA_API_BASE"),
            **llm_settings(config_dir / "labeling.yaml"),
        )

    baseline = None
    artifact = REPO_ROOT / "backend" / "artifacts" / "baseline.joblib"
    if not args.no_baseline and artifact.exists():
        from app.baseline.predict import load_bundle, make_scorer

        bundle = load_bundle(artifact)
        baseline = make_scorer(bundle)
        cfg.router.p_escalate = float(bundle.get("p_escalate", cfg.router.p_escalate))

    result = pipeline.label(
        load_posting(args.job_id, args.csv), policy, profile, llm, cfg, baseline=baseline
    )
    if args.json:
        json.dump(result.model_dump(mode="json"), sys.stdout, indent=2, ensure_ascii=False)
        print()
    else:
        print_result(result)


if __name__ == "__main__":
    main()
