"""Load EMSCAD into `postings` with split = eval | dev and the gold label.

python -m scripts.load_dataset
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings, read_ids
from app.core.db import session_scope
from app.models import Posting
from app.services.posting_service import posting_values, text_hash
from scripts.dataset import check_eval_mapping, read_dataset


def main() -> None:
    df = read_dataset()
    check_eval_mapping(df)
    eval_ids = set(read_ids(get_settings().eval_ids_path))

    rows = []
    for record in df.to_dict(orient="records"):
        values = posting_values(record)
        rows.append(
            {
                "job_id": record["job_id"],
                "source": "emscad",
                "split": "eval" if record["job_id"] in eval_ids else "dev",
                "gold_fraudulent": record.get("fraudulent") == "1",
                "raw": record,
                "text_hash": text_hash(values),
                **values,
            }
        )

    with session_scope() as session:
        for start in range(0, len(rows), 1000):
            chunk = rows[start : start + 1000]
            session.execute(
                insert(Posting).values(chunk).on_conflict_do_nothing(index_elements=["job_id"])
            )
        total = session.scalar(select(func.count()).select_from(Posting))
        eval_fraud = session.scalar(
            select(func.count())
            .select_from(Posting)
            .where(Posting.split == "eval", Posting.gold_fraudulent.is_(True))
        )
    print(f"postings in DB: {total} (eval fraud = {eval_fraud}, expected 100)")


if __name__ == "__main__":
    main()
