"""Step 2 — signals: cheap, deterministic, explainable risk hints.

Signals ROUTE and INFORM; they never label. They are shown to the model as advisory
observations ("may be wrong, verify against the text") and feed the router's risk score.
They deliberately do not mention policy sections: the mapping from text to policy is the
model's job, using the policy loaded at run time.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

from app.agent.types import TEXT_FIELDS, Posting

# EMSCAD anonymizes contact details as tokens like #EMAIL_0b13...#, #PHONE_...#, #URL_...#.
CONTACT_TOKEN_RE = re.compile(r"#(EMAIL|PHONE|URL)_[0-9a-f]+#", re.IGNORECASE)

MESSAGING_TERMS = (
    "whatsapp",
    "telegram",
    "skype",
    "yahoo messenger",
    "hangouts",
    "text us",
    "gmail",
    "yahoo mail",
    "hotmail",
    "@yahoo",
    "@gmail",
    "wechat",
    "viber",
)
FEE_TERMS = (
    "registration fee",
    "application fee",
    "processing fee",
    "starter kit",
    "pay for training",
    "training fee",
    "background check fee",
    "deposit",
    "upfront",
    "up-front",
    "purchase a",
    "one-time fee",
)
MONEY_HANDLING_TERMS = (
    "transfer funds",
    "wire transfer",
    "payment processing",
    "process payments",
    "reship",
    "re-ship",
    "package inspector",
    "receive packages",
    "gift card",
    "western union",
    "moneygram",
    "bitcoin",
    "crypto",
    "cash checks",
    "money order",
)
COMP_RE = re.compile(
    r"\$\s?\d[\d,]*(?:\.\d+)?\s*(?:k\b)?\s*(?:per|/|a|an|each)\s*(?:day|week|hour|hr)\b",
    re.IGNORECASE,
)
COMP_PHRASES = (
    "no experience",
    "work from home",
    "hours a day",
    "hours per day",
    "earn up to",
    "unlimited earning",
    "be your own boss",
    "make money",
)


class Signals(BaseModel):
    contact_tokens: dict[str, int] = {}  # e.g. {"EMAIL": 1, "PHONE": 2}
    messaging_terms: list[str] = []
    fee_terms: list[str] = []
    money_handling_terms: list[str] = []
    comp_patterns: list[str] = []
    no_company_profile: bool = False
    no_logo: bool = False
    no_salary: bool = False
    risk_score: float = 0.0

    def summary(self) -> str:
        """Compact one-line form for the prompt and the trace (no posting text beyond terms)."""
        parts: list[str] = []
        if self.contact_tokens:
            tokens = ", ".join(f"{k}={v}" for k, v in sorted(self.contact_tokens.items()))
            parts.append(f"contact_tokens: {tokens}")
        for name in ("messaging_terms", "fee_terms", "money_handling_terms", "comp_patterns"):
            values = getattr(self, name)
            if values:
                parts.append(f"{name}: {values}")
        missing = [n for n in ("no_company_profile", "no_logo", "no_salary") if getattr(self, n)]
        if missing:
            parts.append(f"missing: {missing}")
        return "; ".join(parts) if parts else "none"


def _all_text(posting: Posting) -> str:
    return "\n".join(posting.text_of(f) for f in TEXT_FIELDS)


def _found(text_lower: str, terms: tuple[str, ...]) -> list[str]:
    return [term for term in terms if term in text_lower]


def extract_signals(posting: Posting, weights: dict[str, float], cap: float = 1.0) -> Signals:
    text = _all_text(posting)
    lower = text.lower()

    contact: dict[str, int] = {}
    for match in CONTACT_TOKEN_RE.finditer(text):
        kind = match.group(1).upper()
        contact[kind] = contact.get(kind, 0) + 1

    comp = [m.group(0) for m in COMP_RE.finditer(text)][:3] + _found(lower, COMP_PHRASES)

    signals = Signals(
        contact_tokens=contact,
        messaging_terms=_found(lower, MESSAGING_TERMS),
        fee_terms=_found(lower, FEE_TERMS),
        money_handling_terms=_found(lower, MONEY_HANDLING_TERMS),
        comp_patterns=comp,
        no_company_profile=not posting.company_profile.strip(),
        no_logo=posting.has_company_logo is False,
        no_salary=not posting.salary_range.strip(),
    )
    signals.risk_score = risk_score(signals, weights, cap)
    return signals


def risk_score(signals: Signals, weights: dict[str, float], cap: float = 1.0) -> float:
    """Weighted sum of signal presence. Weights live in config/labeling.yaml (from dev-split EDA)."""
    present = {
        "contact_tokens": bool(signals.contact_tokens),
        "messaging_terms": bool(signals.messaging_terms),
        "fee_terms": bool(signals.fee_terms),
        "money_handling_terms": bool(signals.money_handling_terms),
        "comp_pattern": bool(signals.comp_patterns),
        "no_company_profile": signals.no_company_profile,
        "no_logo": signals.no_logo,
    }
    score = sum(weights.get(name, 0.0) for name, on in present.items() if on)
    return round(min(cap, score), 4)
