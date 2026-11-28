"""Builds the agent's dependencies from configuration: profiles, pipeline config, LLM clients,
baseline scorer and the per-version policy cache. Everything is loaded once per process."""

from __future__ import annotations

import os
from dataclasses import replace
from functools import lru_cache
from threading import Lock

from sqlalchemy.orm import Session

from app.agent.config import llm_settings, load_pipeline_config, load_pricing, load_profiles
from app.agent.fake_llm import FakeLLM
from app.agent.llm import LiteLLMClient, LLMClient, Pricing
from app.agent.pipeline import BaselineScorer, PipelineConfig
from app.agent.types import ModelProfile, PolicyDoc
from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


@lru_cache(maxsize=1)
def profiles() -> dict[str, ModelProfile]:
    return load_profiles(get_settings().config_dir / "models.yaml")


def get_profile(name: str) -> ModelProfile:
    try:
        return profiles()[name]
    except KeyError as exc:
        raise ValueError(
            f"unknown model profile '{name}', expected one of {sorted(profiles())}"
        ) from exc


@lru_cache(maxsize=1)
def pricing() -> Pricing:
    return load_pricing(get_settings().config_dir / "pricing.yaml")


_baseline: dict | None = None
_baseline_lock = Lock()


def baseline_bundle() -> dict | None:
    """The trained baseline artifact (router signal), or None until `make seed` has trained it.

    Not cached while missing: on a first start the workers come up before the seed job has
    finished training, and they must pick the artifact up once it exists.
    """
    global _baseline
    if _baseline is not None:
        return _baseline
    path = get_settings().baseline_path
    if not path.exists():
        return None
    from app.baseline.predict import load_bundle

    with _baseline_lock:
        if _baseline is None:
            _baseline = load_bundle(path)
            log.info("baseline.loaded", path=str(path), p_escalate=_baseline.get("p_escalate"))
    return _baseline


def baseline_scorer() -> BaselineScorer | None:
    bundle = baseline_bundle()
    if bundle is None:
        return None
    from app.baseline.predict import make_scorer

    return make_scorer(bundle)


@lru_cache(maxsize=1)
def _base_pipeline_config() -> PipelineConfig:
    return load_pipeline_config(get_settings().config_dir / "labeling.yaml")


def pipeline_config() -> PipelineConfig:
    cfg = _base_pipeline_config()
    bundle = baseline_bundle()
    if bundle and bundle.get("p_escalate") is not None:
        # the router threshold chosen on a dev hold-out at training time
        return replace(cfg, router=replace(cfg.router, p_escalate=float(bundle["p_escalate"])))
    return cfg


def is_fake(profile: ModelProfile) -> bool:
    tiers = [t for t in (profile.tier1, profile.tier2) if t is not None]
    return all(t.model.startswith("fake/") for t in tiers)


@lru_cache(maxsize=1)
def _fake_llm() -> FakeLLM:
    return FakeLLM(pricing=pricing())


@lru_cache(maxsize=1)
def _litellm() -> LiteLLMClient:
    settings = get_settings()
    if os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"):
        # Optional prompt-level LLM tracing. Full prompts go to Langfuse only (opt-in),
        # never into our spans or logs.
        import litellm

        litellm.success_callback = ["langfuse"]
        litellm.failure_callback = ["langfuse"]
    return LiteLLMClient(
        pricing=pricing(),
        ollama_api_base=settings.ollama_api_base,
        **llm_settings(settings.config_dir / "labeling.yaml"),
    )


def llm_for(profile: ModelProfile) -> LLMClient:
    return _fake_llm() if is_fake(profile) else _litellm()


# --------------------------------------------------------------------------- policy cache

_policy_cache: dict[int, PolicyDoc] = {}
_policy_lock = Lock()


def policy_doc(session: Session, policy_version_id: int) -> PolicyDoc:
    """Policy content by version id. Published versions are immutable, so caching is safe;
    drafts (dry runs) are always re-read."""
    from app.models import PolicyVersion

    cached = _policy_cache.get(policy_version_id)
    if cached is not None:
        return cached
    row = session.get(PolicyVersion, policy_version_id)
    if row is None:
        raise ValueError(f"policy version {policy_version_id} not found")
    doc = PolicyDoc.model_validate(row.content)
    if row.status != "draft":
        with _policy_lock:
            _policy_cache[policy_version_id] = doc
    return doc
