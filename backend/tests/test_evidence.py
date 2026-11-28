"""Evidence verification: every stored quote must be a verbatim substring of the posting."""

from __future__ import annotations

from app.agent.evidence import (
    EvidenceConfig,
    VerificationStats,
    apply_downgrades,
    locate_quote,
    normalize_with_map,
    verify_section,
)
from app.agent.types import EvidenceQuote, LLMSectionAssessment

CFG = EvidenceConfig()


def check(posting, field, quote):
    match = locate_quote(posting, field, quote, CFG)
    if match is None:
        return None
    text = posting.text_of(match.field)[match.start : match.end]
    return match, text


def test_exact_match(make_posting):
    p = make_posting(description="Please send your SSN and bank details to our HR team today.")
    match, text = check(p, "description", "send your SSN and bank details to")
    assert match.match_type == "exact"
    assert text == "send your SSN and bank details to"


def test_whitespace_case_and_curly_quotes(make_posting):
    p = make_posting(description="Earn “fast cash”   from HOME—no experience needed.")
    match, text = check(p, "description", 'earn "fast cash" from home-no experience needed')
    assert match.match_type == "normalized"
    assert text == "Earn “fast cash”   from HOME—no experience needed"


def test_glued_sentences_space_insensitive(make_posting):
    p = make_posting(description="Strong Excel skills.We are a growing team in Austin.")
    match, text = check(p, "description", "Excel skills. We are a growing team")
    assert match is not None and match.match_type == "normalized"
    assert text == "Excel skills.We are a growing team"


def test_emscad_contact_tokens_kept_verbatim(make_posting):
    p = make_posting(
        description="To complete your application email #EMAIL_0b13a2f9c4d1e7# with your ID."
    )
    match, text = check(p, "description", "email #EMAIL_0b13a2f9c4d1e7# with your ID")
    assert match.match_type == "exact"
    assert "#EMAIL_0b13a2f9c4d1e7#" in text


def test_wrong_field_is_recovered(make_posting):
    p = make_posting(title="Payment Processing Agent - Work From Home")
    match, text = check(p, "description", "Payment Processing Agent")
    assert match.field == "title"
    assert text == "Payment Processing Agent"


def test_fuzzy_snaps_to_raw_text(make_posting):
    raw = "You will receive packages at your home and reship them to our overseas clients weekly."
    p = make_posting(description=raw)
    # one character wrong ("recieve") — the stored text must be the raw substring, not the quote
    match, text = check(
        p,
        "description",
        "You will recieve packages at your home and reship them to our overseas clients",
    )
    assert match.match_type == "fuzzy"
    assert text in raw
    assert "recieve" not in text


def test_fuzzy_window_snaps_to_word_boundaries(make_posting):
    raw = "Work as many hrs as u like, No cost.You can earn $300 to $400 extra a day.No experience required."
    p = make_posting(description=raw)
    match, text = check(p, "description", "You can earn $300 to $450 extra a day")
    assert match.match_type == "fuzzy"
    assert text.startswith("You can earn")
    assert text in raw


def test_unverifiable_quote_is_dropped(make_posting):
    p = make_posting()
    assert (
        check(p, "description", "wire the starter kit fee via Western Union before your first day")
        is None
    )


def test_ellipsis_quotes_are_split_and_verified(make_posting):
    p = make_posting(
        description="Pay a $99 registration fee. Training starts Monday. Fee is non-refundable."
    )
    stats = VerificationStats()
    assessment = LLMSectionAssessment(
        status="MATCH",
        evidence=[
            EvidenceQuote(
                field="description", quote="Pay a $99 registration fee ... Fee is non-refundable"
            )
        ],
        confidence=0.9,
    )
    result = verify_section(p, "§1", assessment, CFG, stats)
    assert [s.text for s in result.spans] == ["Pay a $99 registration fee", "Fee is non-refundable"]


def test_match_without_verified_quote_is_downgraded(make_posting):
    p = make_posting()
    stats = VerificationStats()
    assessment = LLMSectionAssessment(
        status="MATCH",
        evidence=[
            EvidenceQuote(field="description", quote="this text is not in the posting at all")
        ],
    )
    result = verify_section(p, "§2", assessment, CFG, stats)
    assert result.spans == [] and stats.dropped == 1
    assert apply_downgrades([result]) == 1
    assert result.status == "INSUFFICIENT" and result.downgraded


def test_no_match_quotes_are_ignored(make_posting):
    p = make_posting()
    assessment = LLMSectionAssessment(
        status="NO_MATCH",
        evidence=[EvidenceQuote(field="description", quote="Answer customer emails and calls")],
    )
    result = verify_section(p, "§3", assessment, CFG, VerificationStats())
    assert result.spans == []


def test_index_map_roundtrip():
    raw = "  A B​’C  "
    norm, index_map = normalize_with_map(raw)
    assert norm == "a b'c"
    assert len(index_map) == len(norm)
    assert raw[index_map[0]] == "A"
