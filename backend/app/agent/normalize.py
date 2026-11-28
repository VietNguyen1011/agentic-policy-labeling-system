"""Step 1 — normalize: prepare the field-tagged view of a posting that the model reads.

The stored text is never "cleaned": evidence must be quoted verbatim, so we only cap each
field's length for the prompt. Truncation keeps a prefix, so every quote taken from the
truncated text is still a substring of the stored text.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.agent.types import FLAG_FIELDS, METADATA_FIELDS, TEXT_FIELDS, Posting


@dataclass
class NormalizedPosting:
    job_id: str
    fields: dict[str, str]  # text fields as shown to the model (possibly truncated)
    metadata: dict[str, str]  # metadata + flags, rendered as one line
    truncated_fields: list[str] = field(default_factory=list)

    @property
    def truncated(self) -> bool:
        return bool(self.truncated_fields)

    def total_chars(self) -> int:
        return sum(len(text) for text in self.fields.values())


def _flag(value: bool | None) -> str:
    if value is None:
        return "unknown"
    return "1" if value else "0"


def normalize_posting(posting: Posting, max_field_chars: int) -> NormalizedPosting:
    fields: dict[str, str] = {}
    truncated: list[str] = []
    for name in TEXT_FIELDS:
        text = posting.text_of(name)
        if len(text) > max_field_chars:
            text = text[:max_field_chars]
            truncated.append(name)
        fields[name] = text

    metadata: dict[str, str] = {}
    for name in METADATA_FIELDS:
        metadata[name] = getattr(posting, name) or "(empty)"
    for name in FLAG_FIELDS:
        metadata[name] = _flag(getattr(posting, name))

    return NormalizedPosting(
        job_id=posting.job_id, fields=fields, metadata=metadata, truncated_fields=truncated
    )
