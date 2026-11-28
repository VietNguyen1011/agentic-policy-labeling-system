"""Test configuration.

Unit tests (agent, metrics, policy schema) need nothing running. API tests use a separate
Postgres database (`<db>_test`) and run Celery tasks eagerly with the offline FakeLLM, so
the whole suite runs without API keys.
"""

from __future__ import annotations

import os
from pathlib import Path

# --- environment must be set before any `app` import -----------------------------------
_base_url = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://labeler:labeler@localhost:5432/labeler"
)
_prefix, _, _db = _base_url.rpartition("/")
TEST_DATABASE_URL = f"{_prefix}/{_db.split('?')[0]}_test"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["CELERY_EAGER"] = "true"
os.environ["MODEL_PROFILE"] = "fake"
os.environ.pop("OTEL_EXPORTER_OTLP_ENDPOINT", None)

import pytest  # noqa: E402

from app.agent.config import load_pipeline_config, load_policy_yaml, load_pricing, load_profiles  # noqa: E402
from app.agent.fake_llm import FakeLLM  # noqa: E402
from app.agent.types import Posting  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def policy_v1():
    doc = load_policy_yaml(REPO_ROOT / "policies" / "recruitment_fraud_v1.yaml")
    doc.version = "v1"
    return doc


@pytest.fixture
def policy_v2():
    doc = load_policy_yaml(REPO_ROOT / "policies" / "recruitment_fraud_v2.yaml")
    doc.version = "v2"
    return doc


@pytest.fixture
def profiles():
    return load_profiles(REPO_ROOT / "config" / "models.yaml")


@pytest.fixture
def pipeline_cfg():
    return load_pipeline_config(REPO_ROOT / "config" / "labeling.yaml")


@pytest.fixture
def pricing():
    return load_pricing(REPO_ROOT / "config" / "pricing.yaml")


@pytest.fixture
def fake_llm(pricing):
    return FakeLLM(pricing=pricing)


@pytest.fixture
def make_posting():
    def _make(job_id: str = "t1", **fields) -> Posting:
        defaults = {
            "title": "Customer Support Representative",
            "company_profile": "Acme Corp builds accounting software for small businesses since 2004.",
            "description": "Answer customer emails and calls. Log tickets in our CRM. Work with the product team.",
            "requirements": "1+ years in support. Clear written English.",
            "benefits": "Health insurance, 401k, paid time off.",
            "has_company_logo": True,
            "salary_range": "40000-50000",
        }
        defaults.update(fields)
        return Posting(job_id=job_id, **defaults)

    return _make


# --------------------------------------------------------------------------- database


def _ensure_test_database() -> bool:
    import psycopg

    admin_url = (
        TEST_DATABASE_URL.replace("postgresql+psycopg://", "postgresql://").rsplit("/", 1)[0]
        + "/postgres"
    )
    name = TEST_DATABASE_URL.rsplit("/", 1)[1]
    try:
        with psycopg.connect(admin_url, autocommit=True, connect_timeout=3) as conn:
            exists = conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (name,)
            ).fetchone()
            if not exists:
                conn.execute(f'CREATE DATABASE "{name}"')
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def database():
    """A migrated, empty test database. Skips DB tests when Postgres is not reachable."""
    if not _ensure_test_database():
        pytest.skip("Postgres not reachable (start it with `docker compose up -d postgres`)")
    from alembic.config import Config

    from alembic import command
    from app.core.db import get_engine

    engine = get_engine()
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP VIEW IF EXISTS current_labels")
        conn.exec_driver_sql(
            "DROP TABLE IF EXISTS reviews, labels, labeling_runs, policy_versions, postings, alembic_version CASCADE"
        )
    config = Config(str(REPO_ROOT / "backend" / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "backend" / "alembic"))
    command.upgrade(config, "head")
    yield engine


@pytest.fixture
def clean_db(database):
    """Empty all tables and seed policy v1 before each API test."""
    from app.core.config import get_settings
    from app.core.db import session_scope
    from app.services import policy_service, runtime

    with database.begin() as conn:
        conn.exec_driver_sql(
            "TRUNCATE reviews, labels, labeling_runs, policy_versions, postings RESTART IDENTITY CASCADE"
        )
    runtime._policy_cache.clear()
    settings = get_settings()
    with session_scope() as session:
        policy_service.seed_if_empty(
            session, settings.policy_id, settings.policies_dir / "recruitment_fraud_v1.yaml"
        )
    yield database


@pytest.fixture
def client(clean_db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
