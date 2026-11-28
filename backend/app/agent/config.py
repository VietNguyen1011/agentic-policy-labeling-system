"""Load the YAML configuration files into agent objects. Paths are passed in explicitly."""

from __future__ import annotations

from pathlib import Path

import yaml

from app.agent.confidence import ConfidenceConfig
from app.agent.evidence import EvidenceConfig
from app.agent.llm import Pricing
from app.agent.pipeline import PipelineConfig
from app.agent.router import RouterConfig
from app.agent.types import ModelProfile, PolicyDoc


def _read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def load_profiles(path: Path) -> dict[str, ModelProfile]:
    data = _read_yaml(path).get("profiles", {})
    return {name: ModelProfile(name=name, **(spec or {})) for name, spec in data.items()}


def load_pricing(path: Path) -> Pricing:
    return Pricing(table=_read_yaml(path).get("models", {}))


def load_pipeline_config(path: Path) -> PipelineConfig:
    data = _read_yaml(path)
    llm = data.get("llm", {})
    signals = data.get("signals", {})
    return PipelineConfig(
        evidence=EvidenceConfig(**data.get("evidence", {})),
        confidence=ConfidenceConfig(**data.get("confidence", {})),
        router=RouterConfig(**data.get("router", {})),
        signal_weights=dict(signals.get("weights", {})),
        signal_cap=float(signals.get("cap", 1.0)),
        max_field_chars=int(llm.get("max_field_chars", 6000)),
        parse_retries=int(llm.get("parse_retries", 1)),
        repair_retries=int(llm.get("repair_retries", 1)),
    )


def llm_settings(path: Path) -> dict:
    """num_retries / timeout_s for the LiteLLM client."""
    llm = _read_yaml(path).get("llm", {})
    return {
        "num_retries": int(llm.get("num_retries", 3)),
        "timeout_s": float(llm.get("timeout_s", 90)),
    }


def load_policy_yaml(path: Path) -> PolicyDoc:
    return PolicyDoc.model_validate(_read_yaml(path))
