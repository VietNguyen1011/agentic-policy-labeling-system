"""Write data/dev_sample_ids.txt: a stratified dev sample (100 fraud / 200 legit, seed 42).

Used for prompt iteration, threshold calibration and policy dry runs. Never eval ids.

    python -m scripts.build_dev_sample
"""

from __future__ import annotations

from app.core.config import get_settings, read_ids
from scripts.dataset import read_dataset

N_FRAUD, N_LEGIT, SEED = 100, 200, 42


def main() -> None:
    settings = get_settings()
    df = read_dataset()
    eval_ids = set(read_ids(settings.eval_ids_path))
    dev = df[~df["job_id"].isin(eval_ids)]
    fraud = dev[dev["fraudulent"] == "1"].sample(n=N_FRAUD, random_state=SEED)
    legit = dev[dev["fraudulent"] != "1"].sample(n=N_LEGIT, random_state=SEED)
    ids = sorted(set(fraud["job_id"]) | set(legit["job_id"]), key=int)
    assert not set(ids) & eval_ids, "dev sample overlaps eval ids"
    settings.dev_sample_path.write_text("\n".join(ids) + "\n", encoding="utf-8")
    print(f"wrote {len(ids)} ids to {settings.dev_sample_path}")


if __name__ == "__main__":
    main()
