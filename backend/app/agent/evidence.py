"""Step 4 — verify evidence. The ONLY place that produces evidence.

Every quote the model returns is located in the stored posting text. What we keep is the
raw substring `posting.<field>[start:end]`, never the model's version of it, so every
string in `evidence[]` is guaranteed to be a substring of the posting.

Matching ladder, per quote (first hit wins):
  1. exact substring in the named field
  2. normalized match (NFKC, lowercase, unified quotes/dashes, no zero-width chars,
     collapsed whitespace), mapped back to raw offsets through an index map
  3. space-insensitive match (EMSCAD glued sentences: "skills.We are" vs "skills. We are")
  4. steps 1-3 over the other text fields (the model may name the wrong field)
  5. fuzzy: rapidfuzz partial_ratio >= 95 on normalized text, quote >= 20 chars; the
     best raw window is stored with match_type="fuzzy"
  6. otherwise the quote is dropped and recorded in the trace
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from app.agent.types import (
    TEXT_FIELDS,
    EvidenceSpan,
    LLMAssessment,
    LLMSectionAssessment,
    MatchType,
    PolicyDoc,
    Posting,
    SectionResult,
)

ZERO_WIDTH = {"​", "‌", "‍", "⁠", "﻿", "­"}
CHAR_MAP = {
    "‘": "'",
    "’": "'",
    "‚": "'",
    "‛": "'",
    "′": "'",
    "“": '"',
    "”": '"',
    "„": '"',
    "″": '"',
    "‒": "-",
    "–": "-",
    "—": "-",
    "―": "-",
    "−": "-",
}
ELLIPSIS_RE = re.compile(r"\s*(?:\.\.\.|…)\s*")
SURROUNDING = "\"'“”‘’`«» "


@dataclass
class EvidenceConfig:
    fuzzy_min_score: float = 95.0
    fuzzy_min_quote_chars: int = 20
    min_fragment_chars: int = 12


@dataclass
class QuoteMatch:
    field: str
    start: int
    end: int
    match_type: MatchType


@dataclass
class VerificationStats:
    dropped: int = 0
    fuzzy: int = 0
    exact: int = 0
    normalized: int = 0
    unverified: list[dict[str, str]] = field(default_factory=list)  # for the repair prompt


# --------------------------------------------------------------------------- normalization


def normalize_with_map(text: str, drop_spaces: bool = False) -> tuple[str, list[int]]:
    """Normalize `text` for matching and return (normalized, index_map).

    index_map[i] is the raw index of normalized character i, so a hit in the normalized
    text can be mapped back to raw offsets.
    """
    chars: list[str] = []
    index_map: list[int] = []
    previous_was_space = True  # also strips leading whitespace
    for raw_index, raw_char in enumerate(text):
        if raw_char in ZERO_WIDTH:
            continue
        for char in unicodedata.normalize("NFKC", raw_char):
            char = CHAR_MAP.get(char, char)
            for lowered in char.lower():
                if lowered.isspace():
                    if drop_spaces or previous_was_space:
                        continue
                    lowered = " "
                    previous_was_space = True
                else:
                    previous_was_space = False
                chars.append(lowered)
                index_map.append(raw_index)
    # strip one trailing space if present
    if chars and chars[-1] == " ":
        chars.pop()
        index_map.pop()
    return "".join(chars), index_map


def normalize(text: str, drop_spaces: bool = False) -> str:
    return normalize_with_map(text, drop_spaces)[0]


def clean_quote(quote: str) -> str:
    quote = quote.strip().strip(SURROUNDING)
    quote = re.sub(r"(?:\.\.\.|…)$", "", quote).strip()
    quote = re.sub(r"^(?:\.\.\.|…)", "", quote).strip()
    return quote


def split_fragments(quote: str, min_chars: int) -> list[str]:
    """'a ... b' -> ['a', 'b'] (fragments shorter than min_chars are ignored)."""
    parts = [p.strip(SURROUNDING) for p in ELLIPSIS_RE.split(quote)]
    if len(parts) == 1:
        return parts
    return [p for p in parts if len(p) >= min_chars]


# --------------------------------------------------------------------------- matching


def _find_in_text(raw: str, quote: str) -> tuple[int, int, MatchType] | None:
    """Exact, then normalized, then space-insensitive match of `quote` inside `raw`."""
    if not quote:
        return None
    position = raw.find(quote)
    if position >= 0:
        return position, position + len(quote), "exact"

    for drop_spaces in (False, True):
        norm_raw, index_map = normalize_with_map(raw, drop_spaces=drop_spaces)
        norm_quote = normalize(quote, drop_spaces=drop_spaces)
        if len(norm_quote) < 3:
            continue
        position = norm_raw.find(norm_quote)
        if position >= 0:
            start = index_map[position]
            end = index_map[position + len(norm_quote) - 1] + 1
            return start, end, "normalized"
    return None


def _fuzzy_in_text(raw: str, quote: str, cfg: EvidenceConfig) -> tuple[int, int, float] | None:
    norm_quote = normalize(quote)
    if len(norm_quote) < cfg.fuzzy_min_quote_chars:
        return None
    norm_raw, index_map = normalize_with_map(raw)
    if len(norm_raw) < len(norm_quote) * 0.8:
        return None
    alignment = fuzz.partial_ratio_alignment(norm_quote, norm_raw, score_cutoff=cfg.fuzzy_min_score)
    if alignment is None or alignment.dest_end <= alignment.dest_start:
        return None
    start = index_map[alignment.dest_start]
    end = index_map[alignment.dest_end - 1] + 1
    start, end = snap_to_words(raw, start, end)
    if end <= start:
        return None
    return start, end, alignment.score


def snap_to_words(raw: str, start: int, end: int) -> tuple[int, int]:
    """Shrink a fuzzy window so it neither starts nor ends inside a word, and trim
    whitespace/punctuation at the edges (e.g. 'cost.You can' -> 'You can')."""
    if 0 < start < end and raw[start - 1].isalnum() and raw[start].isalnum():
        while start < end and raw[start].isalnum():
            start += 1
    if start < end < len(raw) and raw[end - 1].isalnum() and raw[end].isalnum():
        while end > start and raw[end - 1].isalnum():
            end -= 1
    while start < end and not raw[start].isalnum() and raw[start] not in "$#\"'(":
        start += 1
    while end > start and raw[end - 1].isspace():
        end -= 1
    return start, end


def locate_quote(
    posting: Posting, field_name: str, quote: str, cfg: EvidenceConfig
) -> QuoteMatch | None:
    """Find one quote fragment in the posting. Returns raw offsets or None."""
    named = field_name if field_name in TEXT_FIELDS else None
    order = ([named] if named else []) + [f for f in TEXT_FIELDS if f != named]

    for name in order:
        hit = _find_in_text(posting.text_of(name), quote)
        if hit:
            start, end, match_type = hit
            return QuoteMatch(name, start, end, match_type)

    best: tuple[float, QuoteMatch] | None = None
    for name in order:
        hit = _fuzzy_in_text(posting.text_of(name), quote, cfg)
        if hit:
            start, end, score = hit
            if best is None or score > best[0]:
                best = (score, QuoteMatch(name, start, end, "fuzzy"))
    return best[1] if best else None


# --------------------------------------------------------------------------- per assessment


def verify_section(
    posting: Posting,
    section_id: str,
    assessment: LLMSectionAssessment,
    cfg: EvidenceConfig,
    stats: VerificationStats,
) -> SectionResult:
    spans: list[EvidenceSpan] = []
    dropped: list[str] = []
    seen: set[tuple[str, int, int]] = set()

    # NO_MATCH sections carry no evidence by contract; any stray quotes are ignored.
    quotes = assessment.evidence if assessment.status != "NO_MATCH" else []
    for item in quotes:
        quote = clean_quote(item.quote)
        fragments = split_fragments(quote, cfg.min_fragment_chars) if quote else []
        matched_any = False
        for fragment in fragments:
            match = locate_quote(posting, item.field, fragment, cfg)
            if match is None:
                continue
            matched_any = True
            key = (match.field, match.start, match.end)
            if key in seen:
                continue
            seen.add(key)
            raw_text = posting.text_of(match.field)[match.start : match.end]
            spans.append(
                EvidenceSpan(
                    section_id=section_id,
                    field=match.field,
                    start=match.start,
                    end=match.end,
                    text=raw_text,
                    match_type=match.match_type,
                )
            )
            if match.match_type == "fuzzy":
                stats.fuzzy += 1
            elif match.match_type == "exact":
                stats.exact += 1
            else:
                stats.normalized += 1
        if not matched_any:
            dropped.append(item.quote)
            stats.dropped += 1
            stats.unverified.append(
                {"section_id": section_id, "field": item.field, "quote": item.quote}
            )

    return SectionResult(
        section_id=section_id,
        status=assessment.status,
        note=assessment.note.strip(),
        confidence=assessment.confidence,
        spans=spans,
        dropped_quotes=dropped,
    )


def verify_assessment(
    posting: Posting, assessment: LLMAssessment, policy: PolicyDoc, cfg: EvidenceConfig
) -> tuple[list[SectionResult], VerificationStats]:
    """Verify every quote of every section, in policy order."""
    stats = VerificationStats()
    results = [
        verify_section(posting, sid, assessment.sections[sid], cfg, stats)
        for sid in policy.section_ids()
    ]
    return results, stats


def apply_downgrades(results: list[SectionResult]) -> int:
    """A MATCH with zero verified quotes becomes INSUFFICIENT. Returns how many changed."""
    count = 0
    for result in results:
        if result.status == "MATCH" and not result.spans:
            result.status = "INSUFFICIENT"
            result.downgraded = True
            result.note = (result.note + " [downgraded: no verbatim evidence]").strip()
            count += 1
    return count


def assert_spans_verbatim(posting: Posting, spans: list[EvidenceSpan]) -> None:
    """Invariant check used by the pipeline before returning a result."""
    for span in spans:
        if posting.text_of(span.field)[span.start : span.end] != span.text:
            raise AssertionError(f"evidence span is not verbatim: {span}")
