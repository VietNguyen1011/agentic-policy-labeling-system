"""Prompt rendering. Templates (agent/prompts/*.j2) only loop over what the policy provides."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.agent.normalize import NormalizedPosting
from app.agent.types import TEXT_FIELDS, PolicyDoc, PolicySection

PROMPTS_DIR = Path(__file__).parent / "prompts"


@lru_cache(maxsize=1)
def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(PROMPTS_DIR),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=False,
        autoescape=False,
    )


def render_system(policy: PolicyDoc) -> str:
    """The stable, per-policy-version prefix (cacheable by providers that support caching)."""
    return _env().get_template("system.j2").render(policy=policy, text_fields=TEXT_FIELDS).strip()


def render_user(posting: NormalizedPosting, signals_summary: str) -> str:
    return (
        _env()
        .get_template("user.j2")
        .render(posting=posting, signals_summary=signals_summary)
        .strip()
    )


def render_repair(unverified: list[dict[str, str]]) -> str:
    return _env().get_template("repair.j2").render(unverified=unverified).strip()


def render_parse_retry(error: str, section_ids: list[str]) -> str:
    return (
        _env()
        .get_template("parse_retry.j2")
        .render(error=error[:1500], section_ids=section_ids)
        .strip()
    )


def render_section_check(policy: PolicyDoc, section: PolicySection) -> str:
    return (
        _env()
        .get_template("section_check.j2")
        .render(policy=policy, section=section, text_fields=TEXT_FIELDS)
        .strip()
    )
