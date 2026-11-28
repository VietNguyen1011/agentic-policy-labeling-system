"""EDA on the DEV split: token lengths (cost model input) and signal lift (router weights).

python -m scripts.eda   -> prints and writes results/eda.md
"""

from __future__ import annotations

import statistics

import tiktoken

from app.agent.signals import extract_signals
from app.agent.types import TEXT_FIELDS, Posting
from app.core.config import get_settings, read_ids
from app.services.posting_service import posting_values
from scripts.dataset import read_dataset


def main() -> None:
    settings = get_settings()
    df = read_dataset()
    eval_ids = set(read_ids(settings.eval_ids_path))
    dev = df[~df["job_id"].isin(eval_ids)]
    enc = tiktoken.get_encoding("cl100k_base")
    lines = [
        "# EDA (dev split only)",
        "",
        f"Rows: {len(dev)} · fraud rate {(dev['fraudulent'] == '1').mean():.3%}",
        "",
    ]

    lines += [
        "## Tokens per field (cl100k_base, approximate)",
        "",
        "| field | mean | p50 | p95 |",
        "|---|---|---|---|",
    ]
    sample = dev.sample(n=min(3000, len(dev)), random_state=42)
    totals = [0] * len(sample)
    for name in TEXT_FIELDS:
        counts = [len(enc.encode(t)) for t in sample[name]]
        totals = [a + b for a, b in zip(totals, counts, strict=True)]
        q = statistics.quantiles(counts, n=20)
        lines.append(
            f"| {name} | {statistics.mean(counts):.0f} | {statistics.median(counts):.0f} | {q[18]:.0f} |"
        )
    q = statistics.quantiles(totals, n=20)
    lines.append(
        f"| **all text fields** | {statistics.mean(totals):.0f} | {statistics.median(totals):.0f} | {q[18]:.0f} |"
    )

    lines += [
        "",
        "## Fraud rate by signal (dev split)",
        "",
        "| signal | share of postings | fraud rate when present | lift vs base |",
        "|---|---|---|---|",
    ]
    base = (dev["fraudulent"] == "1").mean()
    present: dict[str, list[bool]] = {}
    fraud = []
    for record in dev.to_dict(orient="records"):
        posting = Posting(job_id=record["job_id"], **posting_values(record))
        s = extract_signals(posting, {})
        fraud.append(record["fraudulent"] == "1")
        flags = {
            "contact_tokens": bool(s.contact_tokens),
            "messaging_terms": bool(s.messaging_terms),
            "fee_terms": bool(s.fee_terms),
            "money_handling_terms": bool(s.money_handling_terms),
            "comp_pattern": bool(s.comp_patterns),
            "no_company_profile": s.no_company_profile,
            "no_logo": s.no_logo,
            "no_salary": s.no_salary,
            "telecommuting": bool(posting.telecommuting),
        }
        for k, v in flags.items():
            present.setdefault(k, []).append(v)
    for name, values in present.items():
        n = sum(values)
        rate = sum(f for f, v in zip(fraud, values, strict=True) if v) / n if n else 0.0
        lines.append(f"| {name} | {n / len(values):.1%} | {rate:.1%} | {rate / base:.1f}x |")
    lines += [
        "",
        "Reading: missing fields (no logo, no company profile) carry real lift but are common among",
        "legitimate postings too — weak signals, consistent with guidance G3. They feed the router's",
        "risk score only; they never label.",
    ]
    text = "\n".join(lines)
    settings.results_dir.mkdir(exist_ok=True)
    (settings.results_dir / "eda.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
