"""API startup step (after `alembic upgrade head`): make sure policy v1 exists and is active.

python -m scripts.bootstrap
"""

from __future__ import annotations

from app.core.config import get_settings
from app.core.db import session_scope
from app.services import policy_service


def main() -> None:
    settings = get_settings()
    with session_scope() as session:
        created = policy_service.seed_if_empty(
            session, settings.policy_id, settings.policies_dir / "recruitment_fraud_v1.yaml"
        )
    print("seeded policy v1 (active)" if created else "policy already present")


if __name__ == "__main__":
    main()
