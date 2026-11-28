"""Eval reports from DB rows: metrics JSON, predictions, error list, and the RESULTS.md tables."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.eval.metrics import Prediction, compute_report
from app.models import Label, LabelingRun, PolicyVersion, Posting
from app.services import runtime

AUTO_START = "<!-- AUTO:START -->"
AUTO_END = "<!-- AUTO:END -->"


def load_predictions(session: Session, run_id: int) -> list[Prediction]:
    rows = session.execute(
        select(Label, Posting.gold_fraudulent)
        .join(Posting, Posting.job_id == Label.job_id)
        .where(Label.run_id == run_id)
        .order_by(Label.job_id)
    ).all()
    preds = []
    for label, gold in rows:
        preds.append(
            Prediction(
                job_id=label.job_id,
                gold=bool(gold),
                label=label.label,
                status=label.status if label.status != "PENDING" else "PENDING",
                confidence=label.confidence,
                cost_usd=float(label.cost_usd or 0.0),
                latency_ms=label.latency_ms,
                queue_ms=label.queue_ms,
                tier_used=label.tier_used,
                tier1_label=label.tier1_label,
                escalation_reason=label.escalation_reason,
                baseline_p=label.baseline_p,
                policy_sections=list(label.policy_sections or []),
                section_results=list(label.section_results or []),
                output_tokens=label.output_tokens or 0,
                input_tokens=label.input_tokens or 0,
            )
        )
    return preds


def run_meta(session: Session, run: LabelingRun) -> dict:
    version = session.get(PolicyVersion, run.policy_version_id)
    profile = runtime.profiles().get(run.model_profile)
    models = [t.model for t in (profile.tier1, profile.tier2) if t is not None] if profile else []
    return {
        "run_id": run.id,
        "kind": run.kind,
        "model_profile": run.model_profile,
        "models": models,
        "policy_version": version.version if version else None,
        "status": run.status,
        "total": run.total,
        "subset": bool(run.params.get("subset")),
        "hardware": run.params.get("hardware"),
        "concurrency": run.params.get("concurrency"),
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def baseline_threshold() -> float | None:
    bundle = runtime.baseline_bundle()
    return (
        float(bundle["p_operating"]) if bundle and bundle.get("p_operating") is not None else None
    )


def build_report(session: Session, run_id: int) -> tuple[dict, list[Prediction]]:
    run = session.get(LabelingRun, run_id)
    if run is None:
        raise LookupError(f"run {run_id} not found")
    preds = load_predictions(session, run_id)
    report = compute_report(preds, baseline_threshold=baseline_threshold())
    report["meta"] = run_meta(session, run)
    return report, preds


# --------------------------------------------------------------------------- artifacts


def _quote(text: str, limit: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def errors_markdown(session: Session, run_id: int, preds: list[Prediction]) -> str:
    """Every FN / FP (NR counted as flagged) with sections, notes and verified quotes."""
    titles = dict(
        session.execute(
            select(Posting.job_id, Posting.title).where(
                Posting.job_id.in_([p.job_id for p in preds])
            )
        ).all()
    )
    fn = [p for p in preds if p.gold and p.label == "ALLOWED"]
    fp = [p for p in preds if not p.gold and p.label in ("VIOLATING", "NEEDS_REVIEW")]
    failed = [p for p in preds if p.status != "DONE"]
    lines = [
        f"# Errors for run {run_id}",
        "",
        f"FN (fraud -> ALLOWED): {len(fn)} · FP (legit -> flagged): {len(fp)} · FAILED: {len(failed)}",
        "",
    ]
    for heading, group in (("False negatives", fn), ("False positives", fp), ("Failed", failed)):
        lines += [f"## {heading}", ""]
        for p in group:
            lines.append(
                f"### {p.job_id} — {_quote(titles.get(p.job_id) or '', 80)}  \n"
                f"gold={'fraud' if p.gold else 'legit'} · label={p.label} · sections={p.policy_sections} · "
                f"conf={p.confidence} · tier={p.tier_used} · baseline_p={p.baseline_p}"
            )
            for r in p.section_results:
                if r.get("status") != "NO_MATCH" or r.get("dropped_quotes"):
                    quotes = "; ".join(f'"{_quote(s["text"])}"' for s in r.get("spans", []))
                    lines.append(f"- {r['section_id']} {r['status']}: {r.get('note', '')} {quotes}")
            lines.append("")
    return "\n".join(lines)


def write_artifacts(
    session: Session, report: dict, preds: list[Prediction], out_root: Path
) -> Path:
    meta = report["meta"]
    out_dir = out_root / f"run-{meta['run_id']}-{meta['model_profile']}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.json").write_text(
        json.dumps(report, indent=2, default=str), encoding="utf-8"
    )
    with (out_dir / "predictions.jsonl").open("w", encoding="utf-8") as handle:
        for p in preds:
            handle.write(
                json.dumps(
                    {
                        "job_id": p.job_id,
                        "gold": p.gold,
                        "label": p.label,
                        "status": p.status,
                        "policy_sections": p.policy_sections,
                        "confidence": p.confidence,
                        "tier_used": p.tier_used,
                        "escalation_reason": p.escalation_reason,
                        "baseline_p": p.baseline_p,
                        "cost_usd": p.cost_usd,
                        "latency_ms": p.latency_ms,
                    }
                )
                + "\n"
            )
    (out_dir / "errors.md").write_text(
        errors_markdown(session, meta["run_id"], preds), encoding="utf-8"
    )
    return out_dir


# --------------------------------------------------------------------------- RESULTS.md


def _fmt(value: object, digits: int = 3) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _ms(value: float | None) -> str:
    return "—" if value is None else f"{value / 1000:.1f} s"


def _latest_reports(results_dir: Path) -> dict[str, dict]:
    """Latest full (non-subset) report per system name."""
    latest: dict[str, tuple[str, dict]] = {}
    for path in results_dir.glob("*/metrics.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        meta = data.get("meta", {})
        if meta.get("subset"):
            continue
        name = meta.get("model_profile", path.parent.name)
        stamp = meta.get("finished_at") or meta.get("created_at") or ""
        if name not in latest or stamp > latest[name][0]:
            latest[name] = (stamp, data)
    return {k: v[1] for k, v in latest.items()}


def comparison_table(reports: dict[str, dict]) -> str:
    order = ["baseline", "local", "cascade", "large_only", "fake"]
    names = sorted(reports, key=lambda n: order.index(n) if n in order else 99)
    lines = [
        "| System | Models | Precision | Recall | F1 | NR rate | Precision @4.8% | $/1k (eval mix) | $/1k (@4.8%) | p50 | p95 | Escalated |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name in names:
        r = reports[name]
        meta = r.get("meta", {})
        if name == "baseline":
            m = r["metrics"]
            lines.append(
                f"| baseline (TF-IDF + LR, not a labeler) | sklearn | {_fmt(m['precision'])} | {_fmt(m['recall'])} | "
                f"{_fmt(m['f1'])} | n/a | {_fmt(m['precision_at_prod_prevalence'])} | ~0 | ~0 | <0.01 s | <0.01 s | — |"
            )
            continue
        m = r["metrics"]["nr_positive"]
        lat = r["latency"]
        cost_eval = r["cost_per_1k_eval_mix"]
        cost_prev = r["cost_per_1k_at_prevalence"]
        if name == "local":
            cost_eval_s = cost_prev_s = f"$0 API ({_fmt(r.get('tokens_per_second'), 1)} tok/s)"
        else:
            cost_eval_s, cost_prev_s = f"${cost_eval:.2f}", f"${cost_prev:.2f}"
        esc = r["tiers"].get("escalation_rate")
        lines.append(
            f"| {name} | {', '.join(meta.get('models', []))} | {_fmt(m['precision'])} | {_fmt(m['recall'])} | {_fmt(m['f1'])} | "
            f"{_fmt(r['nr_rate'])} | {_fmt(m['precision_at_prod_prevalence'])} | {cost_eval_s} | {cost_prev_s} | "
            f"{_ms(lat['agent_p50_ms'])} | {_ms(lat['agent_p95_ms'])} | {_fmt(esc) if esc is not None else '—'} |"
        )
    return "\n".join(lines)


def run_section(name: str, r: dict) -> str:
    meta = r.get("meta", {})
    cm = r["confusion_matrix"]
    lines = [
        f"### {name} — run {meta.get('run_id')} (policy {meta.get('policy_version')}, n={r['n']}, failed={r['failed']})",
        "",
        "| gold \\ predicted | VIOLATING | NEEDS_REVIEW | ALLOWED |",
        "|---|---|---|---|",
        f"| fraud ({r['n_fraud']}) | {cm['fraud']['VIOLATING']} | {cm['fraud']['NEEDS_REVIEW']} | {cm['fraud']['ALLOWED']} |",
        f"| legit ({r['n_legit']}) | {cm['legit']['VIOLATING']} | {cm['legit']['NEEDS_REVIEW']} | {cm['legit']['ALLOWED']} |",
        "",
        "| NR treatment | Precision | Recall | F1 | Precision @4.8% |",
        "|---|---|---|---|---|",
    ]
    for treatment, label in (
        ("nr_positive", "NR → positive (headline)"),
        ("nr_negative", "NR → negative (automation only)"),
        ("nr_excluded", f"NR excluded (NR rate {_fmt(r['nr_rate'])})"),
    ):
        m = r["metrics"][treatment]
        lines.append(
            f"| {label} | {_fmt(m['precision'])} | {_fmt(m['recall'])} | {_fmt(m['f1'])} | {_fmt(m['precision_at_prod_prevalence'])} |"
        )
    lat, ev, tiers, gap = r["latency"], r["evidence"], r["tiers"], r["gold_policy_gap"]
    lines += [
        "",
        f"- Latency (agent): p50 {_ms(lat['agent_p50_ms'])}, p95 {_ms(lat['agent_p95_ms'])}; end-to-end incl. queue: p50 {_ms(lat['e2e_p50_ms'])}, p95 {_ms(lat['e2e_p95_ms'])} (concurrency {meta.get('concurrency') or 'n/a'})",
        f"- Cost per 1k: ${r['cost_per_1k_eval_mix']:.3f} on the eval mix, ${r['cost_per_1k_at_prevalence']:.3f} reweighted to 4.8% prevalence",
        f"- Tiers: escalation rate {_fmt(tiers.get('escalation_rate'))}, tier-1/tier-2 agreement {_fmt(tiers.get('tier1_tier2_agreement'))}, reasons {tiers.get('escalation_reasons')}",
        f"- Evidence: {ev['quotes_total']} quotes — exact {ev['exact']}, normalized {ev['normalized']}, fuzzy {ev['fuzzy']}, dropped {ev['dropped']}; MATCH sections downgraded {ev['downgraded_sections']}/{ev['match_sections']}",
        f"- Gold–policy gap: {gap['count']} gold-fraud postings labeled ALLOWED with every section NO_MATCH; the baseline flags {gap['baseline_flags']} of them",
    ]
    if meta.get("hardware"):
        lines.append(
            f"- Hardware: {meta['hardware']}; {_fmt(r.get('tokens_per_second'), 1)} output tokens/s per request"
        )
    lines += [
        "",
        "Calibration (confidence bucket vs. agreement with gold, NR as flagged):",
        "",
        "| bucket | n | agreement | VIOLATING n | VIOLATING precision |",
        "|---|---|---|---|---|",
    ]
    for row in r["calibration"]:
        lines.append(
            f"| {row['bucket']} | {row['n']} | {_fmt(row['agreement_with_gold'])} | {row['violating_n']} | {_fmt(row['violating_precision'])} |"
        )
    return "\n".join(lines)


def update_results_md(results_dir: Path, results_md: Path) -> None:
    reports = _latest_reports(results_dir)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    body = [
        f"_Generated by `scripts/run_eval.py` on {stamp} from `results/*/metrics.json`._",
        "",
        "### Comparison (fixed 400-id eval set, NR counted as flagged)",
        "",
        comparison_table(reports),
        "",
    ]
    for name, r in sorted(reports.items()):
        if name != "baseline":
            body += [run_section(name, r), ""]
    if "baseline" in reports:
        b = reports["baseline"]["metrics"]
        body += [
            "### baseline classifier",
            "",
            f"TF-IDF (word 1–2, char 3–5) + metadata flags, logistic regression trained on the dev split only. "
            f"Threshold {b['threshold']:.3f} (chosen on dev out-of-fold predictions). PR-AUC {b['pr_auc']:.3f}; "
            f"TP {b['tp']}, FP {b['fp']}, FN {b['fn']}, TN {b['tn']}.",
            "",
        ]
    block = "\n".join(body)
    text = (
        results_md.read_text(encoding="utf-8")
        if results_md.exists()
        else f"# Results\n\n{AUTO_START}\n{AUTO_END}\n"
    )
    if AUTO_START not in text:
        text += f"\n{AUTO_START}\n{AUTO_END}\n"
    pattern = re.compile(re.escape(AUTO_START) + r".*?" + re.escape(AUTO_END), re.DOTALL)
    text = pattern.sub(lambda _: f"{AUTO_START}\n{block}\n{AUTO_END}", text)
    results_md.write_text(text, encoding="utf-8")
