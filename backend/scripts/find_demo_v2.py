"""Find DEV postings for the policy-v2 demo (§6 recruitment-based earnings / MLM).

Searches the dev split for MLM wording and writes data/demo_v2_ids.txt: candidates plus a
few ordinary postings as controls (they should not flip).

    python -m scripts.find_demo_v2 [--n 8] [--controls 3]
"""

from __future__ import annotations

import argparse
import re

from app.core.config import get_settings, read_ids
from scripts.dataset import read_dataset

TERMS = [
    "network marketing",
    "downline",
    "recruit others",
    "residual income",
    "be your own boss",
    "multi-level",
    "mlm",
    "build your team",
    "starter kit",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=8)
    parser.add_argument("--controls", type=int, default=3)
    args = parser.parse_args()
    settings = get_settings()
    df = read_dataset()
    dev = df[~df["job_id"].isin(set(read_ids(settings.eval_ids_path)))].copy()
    text = (
        dev["title"]
        + " "
        + dev["company_profile"]
        + " "
        + dev["description"]
        + " "
        + dev["benefits"]
    ).str.lower()
    dev["hits"] = text.apply(
        lambda t: [term for term in TERMS if re.search(rf"\b{re.escape(term)}\b", t)]
    )
    dev["n_hits"] = dev["hits"].apply(len)
    # one posting per distinct text (EMSCAD has many duplicated MLM ads), most hits first
    dev["text_key"] = dev["title"].str.lower().str.strip() + "|" + dev["description"].str[:120]
    candidates = (
        dev[dev["n_hits"] > 0]
        .sort_values(["n_hits", "fraudulent"], ascending=False)
        .drop_duplicates("text_key")
        .drop_duplicates("title")
        .head(args.n)
    )
    for _, row in candidates.iterrows():
        print(
            f"{row['job_id']:>6}  fraud={row['fraudulent']}  hits={row['hits']}  {row['title'][:70]}"
        )
    controls = dev[(dev["n_hits"] == 0) & (dev["fraudulent"] == "0")].sample(
        n=args.controls, random_state=7
    )
    ids = list(candidates["job_id"]) + list(controls["job_id"])
    path = settings.data_dir / "demo_v2_ids.txt"
    path.write_text("\n".join(ids) + "\n", encoding="utf-8")
    print(
        f"wrote {len(ids)} ids ({len(candidates)} candidates + {len(controls)} controls) to {path}"
    )


if __name__ == "__main__":
    main()
