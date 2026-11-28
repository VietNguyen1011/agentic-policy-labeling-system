"""FakeLLM: an offline stand-in for a real model (tests, CI and the no-key demo).

Two modes:
  * scripted — `script[job_id]` is a list of responses (JSON string, dict, or an Exception
    to raise) consumed in call order. Tests use it to drive exact paths: hallucinated quote
    -> repair -> downgrade, escalation, provider failure.
  * heuristic — keyword cues mapped onto WHATEVER sections the rendered policy contains,
    by matching cue words against each section's definition text in the system prompt.
    Quotes are cut verbatim from the posting. It knows no section ids, so a v2 policy with
    a new section works without changing this file.

It is deliberately simple: it exists to exercise the pipeline, not to be a good labeler.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from app.agent.llm import LLMError, LLMRequest, LLMResponse, Pricing

SECTION_RE = re.compile(r"^### (\S+) — (.+)\nDefinition: (.+)$", re.MULTILINE)
FIELD_RE = re.compile(r'<field name="(\w+)">(.*?)</field>', re.DOTALL)
JOB_ID_RE = re.compile(r'<posting job_id="([^"]*)">')
MONEY_PER_PERIOD_RE = re.compile(r"\$\s?\d[\d,]*\s*(?:per|/|a)\s*(?:week|day|hour)", re.IGNORECASE)


@dataclass
class Cue:
    phrases: tuple[str, ...]
    definition_words: tuple[str, ...]  # matched against the section definitions in the prompt
    regex: re.Pattern[str] | None = None


CUES: tuple[Cue, ...] = (
    Cue(
        (
            "registration fee",
            "starter kit",
            "pay for training",
            "processing fee",
            "application fee",
        ),
        ("pay",),
    ),
    Cue(
        (
            "bank details",
            "bank account",
            "social security",
            "ssn",
            "copy of your id",
            "whatsapp",
            "telegram",
        ),
        ("sensitive data", "off-platform"),
    ),
    Cue(
        (
            "reship",
            "gift card",
            "western union",
            "moneygram",
            "transfer funds",
            "payment processing agent",
        ),
        ("forwarding",),
    ),
    Cue((), ("disproportionate",), regex=MONEY_PER_PERIOD_RE),
    Cue(("downline", "network marketing", "recruit others", "residual income"), ("recruiting",)),
)


def _window(text: str, start: int, end: int, pad: int = 70) -> str:
    """A verbatim slice of `text` around [start, end), snapped to word boundaries."""
    left = max(0, start - pad)
    right = min(len(text), end + pad)
    if left > 0:
        space = text.find(" ", left, start)
        left = space + 1 if space != -1 else left
    if right < len(text):
        space = text.rfind(" ", end, right)
        right = space if space != -1 else right
    return text[left:right].strip()


@dataclass
class FakeLLM:
    script: dict[str, list[object]] = field(default_factory=dict)
    pricing: Pricing | None = None
    calls: list[LLMRequest] = field(default_factory=list)

    def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls.append(request)
        job_id = request.job_id or self._job_id(request)
        queue = self.script.get(job_id)
        if queue:
            item = queue.pop(0)
            if isinstance(item, Exception):
                raise LLMError(f"{request.model_cfg.model}: {item}")
            content = item if isinstance(item, str) else json.dumps(item)
        else:
            content = json.dumps(self._heuristic(request))
        return self._response(request, content)

    # ------------------------------------------------------------------ helpers

    def _job_id(self, request: LLMRequest) -> str:
        for message in request.messages:
            match = JOB_ID_RE.search(str(message.get("content", "")))
            if match:
                return match.group(1)
        return ""

    def _response(self, request: LLMRequest, content: str) -> LLMResponse:
        prompt_chars = len(request.system) + sum(
            len(str(m.get("content", ""))) for m in request.messages
        )
        input_tokens = prompt_chars // 4
        output_tokens = max(1, len(content) // 4)
        cached = len(request.system) // 4 if request.model_cfg.prompt_cache else 0
        cost = 0.0
        if self.pricing:
            cost = (
                self.pricing.cost(request.model_cfg.model, input_tokens, output_tokens, cached)
                or 0.0
            )
        return LLMResponse(
            content=content,
            model=request.model_cfg.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached,
            cost_usd=cost,
            latency_ms=0,
            finish_reason="stop",
        )

    def _heuristic(self, request: LLMRequest) -> dict:
        sections = SECTION_RE.findall(request.system)  # [(id, title, definition), ...]
        user_text = str(request.messages[0].get("content", "")) if request.messages else ""
        fields = {name: text for name, text in FIELD_RE.findall(user_text)}
        large = "large" in request.model_cfg.model

        assessments: dict[str, dict] = {
            sid: {
                "evidence": [],
                "note": "No indicator found.",
                "status": "NO_MATCH",
                "confidence": 0.85,
            }
            for sid, _, _ in sections
        }
        found: list[str] = []
        for cue in CUES:
            target = next(
                (
                    sid
                    for sid, _, definition in sections
                    if any(w in definition.lower() for w in cue.definition_words)
                ),
                None,
            )
            if target is None or assessments[target]["status"] == "MATCH":
                continue
            hit = self._find_cue(cue, fields)
            if hit is None:
                continue
            field_name, quote = hit
            assessments[target] = {
                "evidence": [{"field": field_name, "quote": quote}],
                "note": "Keyword cue found in the posting.",
                "status": "MATCH",
                "confidence": 0.8,
            }
            found.append(target)

        unverifiable = next(
            (sid for sid, _, definition in sections if "no company profile" in definition.lower()),
            None,
        )
        if (
            unverifiable
            and fields.get("company_profile", "(empty)") == "(empty)"
            and unverifiable not in found
        ):
            assessments[unverifiable] = {
                "evidence": [],
                "note": "The company profile is empty.",
                "status": "INSUFFICIENT",
                "confidence": 0.6,
            }

        if request.schema_name == "section_check":
            # single-section check: the system prompt contains exactly one section
            return (
                next(iter(assessments.values()))
                if assessments
                else {"evidence": [], "note": "", "status": "NO_MATCH", "confidence": 0.5}
            )

        rationale = (
            f"Keyword cues found for {', '.join(found)}."
            if found
            else "No section indicators found in the text."
        )
        return {
            "sections": assessments,
            "guidance_applied": [],
            "rationale": f"[fake model] {rationale}",
            "overall_confidence": (0.85 if found else 0.9) + (0.05 if large else 0.0),
        }

    def _find_cue(self, cue: Cue, fields: dict[str, str]) -> tuple[str, str] | None:
        for field_name, text in fields.items():
            if text == "(empty)":
                continue
            if cue.regex is not None:
                match = cue.regex.search(text)
                if match:
                    return field_name, _window(text, match.start(), match.end())
            for phrase in cue.phrases:
                match = re.search(re.escape(phrase), text, re.IGNORECASE)
                if match:
                    return field_name, _window(text, match.start(), match.end())
        return None
