"""Application settings from environment variables (see .env.example)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repo root is three levels above app/
_DEFAULT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: str = "postgresql+psycopg://labeler:labeler@localhost:5432/labeler"
    redis_url: str = "redis://localhost:6379/0"
    model_profile: str = "cascade"
    policy_id: str = "recruitment-fraud"
    ollama_api_base: str | None = None

    otel_exporter_otlp_endpoint: str | None = None
    otel_service_name: str = "labeler-api"
    jaeger_ui_url: str | None = None

    # Run Celery tasks inline (tests, single-process debugging).
    celery_eager: bool = False
    worker_concurrency: int = 4
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    log_level: str = "INFO"

    repo_root: Path = _DEFAULT_ROOT

    @property
    def config_dir(self) -> Path:
        return self.repo_root / "config"

    @property
    def policies_dir(self) -> Path:
        return self.repo_root / "policies"

    @property
    def data_dir(self) -> Path:
        return self.repo_root / "data"

    @property
    def results_dir(self) -> Path:
        return self.repo_root / "results"

    @property
    def artifacts_dir(self) -> Path:
        return self.repo_root / "backend" / "artifacts"

    @property
    def baseline_path(self) -> Path:
        return self.artifacts_dir / "baseline.joblib"

    @property
    def eval_ids_path(self) -> Path:
        return self.data_dir / "eval_ids.txt"

    @property
    def dev_sample_path(self) -> Path:
        return self.data_dir / "dev_sample_ids.txt"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def read_ids(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@lru_cache(maxsize=1)
def eval_ids() -> frozenset[str]:
    """The 400 fixed evaluation ids. Only scripts/run_eval.py may label them."""
    return frozenset(read_ids(get_settings().eval_ids_path))
