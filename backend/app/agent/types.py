"""Core data types of the labeling agent.

Pure Pydantic models — no database, HTTP or framework imports. Everything the agent
reads (posting, policy, model profile) and produces (AgentResult + trace) is defined here.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Label = Literal["VIOLATING", "ALLOWED", "NEEDS_REVIEW"]
SectionStatus = Literal["MATCH", "INSUFFICIENT", "NO_MATCH"]
MatchType = Literal["exact", "normalized", "fuzzy"]

# Free-text fields of a posting. Evidence may only quote these (assumption A3): never
# metadata, never our own pre-computed signals.
TEXT_FIELDS: tuple[str, ...] = (
    "title",
    "company_profile",
    "description",
    "requirements",
    "benefits",
)
METADATA_FIELDS: tuple[str, ...] = (
    "location",
    "department",
    "salary_range",
    "employment_type",
    "required_experience",
    "required_education",
    "industry",
    "function",
)
FLAG_FIELDS: tuple[str, ...] = ("telecommuting", "has_company_logo", "has_questions")


# --------------------------------------------------------------------------- posting


class Posting(BaseModel):
    """A job posting as stored. Missing text is the empty string, never None or "nan"."""

    job_id: str
    title: str = ""
    company_profile: str = ""
    description: str = ""
    requirements: str = ""
    benefits: str = ""
    location: str = ""
    department: str = ""
    salary_range: str = ""
    employment_type: str = ""
    required_experience: str = ""
    required_education: str = ""
    industry: str = ""
    function: str = ""
    telecommuting: bool | None = None
    has_company_logo: bool | None = None
    has_questions: bool | None = None

    @field_validator(*TEXT_FIELDS, *METADATA_FIELDS, mode="before")
    @classmethod
    def _none_to_empty(cls, value: object) -> str:
        if value is None:
            return ""
        return str(value)

    def text_of(self, field: str) -> str:
        if field not in TEXT_FIELDS:
            raise ValueError(f"not a text field: {field}")
        return getattr(self, field)

    def is_empty(self) -> bool:
        return not any(self.text_of(f).strip() for f in TEXT_FIELDS)


# --------------------------------------------------------------------------- policy


class PolicyLabels(BaseModel):
    """Label names used by the policy. Fixed by the output contract; rendered into the prompt."""

    violating: Literal["VIOLATING"] = "VIOLATING"
    allowed: Literal["ALLOWED"] = "ALLOWED"
    review: Literal["NEEDS_REVIEW"] = "NEEDS_REVIEW"


class PolicySection(BaseModel):
    id: str = Field(min_length=1, max_length=16)
    title: str = Field(min_length=1)
    definition: str = Field(min_length=10)
    outcome_if_alone: Literal["VIOLATING", "NEEDS_REVIEW"]

    @field_validator("title", "definition")
    @classmethod
    def _strip(cls, value: str) -> str:
        return " ".join(value.split())


class PolicyGuidance(BaseModel):
    id: str = Field(min_length=1, max_length=16)
    text: str = Field(min_length=3)


class DecisionRules(BaseModel):
    soft_sections_to_violate: int = Field(default=2, ge=1)
    insufficient_yields_review: bool = True


class ExampleExpectation(BaseModel):
    label: Label
    sections: list[str] = []


class PolicyExample(BaseModel):
    job_id: str
    excerpt: str = Field(min_length=1)
    expected: ExampleExpectation


class PolicyDoc(BaseModel):
    """A policy version. Stored as JSON in policy_versions.content, edited as YAML."""

    policy_id: str = Field(min_length=1)
    version: str | None = None  # set by the server on publish; ignored in drafts
    title: str = Field(min_length=1)
    labels: PolicyLabels = PolicyLabels()
    preamble: str = Field(min_length=1)
    sections: list[PolicySection] = Field(min_length=1)
    guidance: list[PolicyGuidance] = []
    decision: DecisionRules = DecisionRules()
    examples: list[PolicyExample] = []

    @field_validator("preamble")
    @classmethod
    def _strip_preamble(cls, value: str) -> str:
        return " ".join(value.split())

    @model_validator(mode="after")
    def _check_ids(self) -> PolicyDoc:
        section_ids = [s.id for s in self.sections]
        if len(section_ids) != len(set(section_ids)):
            raise ValueError(f"section ids must be unique, got {section_ids}")
        guidance_ids = [g.id for g in self.guidance]
        if len(guidance_ids) != len(set(guidance_ids)):
            raise ValueError(f"guidance ids must be unique, got {guidance_ids}")
        for example in self.examples:
            unknown = set(example.expected.sections) - set(section_ids)
            if unknown:
                raise ValueError(
                    f"example {example.job_id} references unknown sections {sorted(unknown)}"
                )
        return self

    def section(self, section_id: str) -> PolicySection:
        for section in self.sections:
            if section.id == section_id:
                return section
        raise KeyError(section_id)

    def section_ids(self) -> list[str]:
        return [s.id for s in self.sections]


# --------------------------------------------------------------------------- model profile


class ModelConfig(BaseModel):
    model: str
    max_tokens: int = 2000
    temperature: float | None = None  # None = do not send (Claude 5.5 rejects sampling params)
    prompt_cache: bool = False
    timeout_s: float | None = None
    params: dict[str, object] = {}
    fallbacks: list[str] = []


class ModelProfile(BaseModel):
    name: str
    description: str = ""
    tier1: ModelConfig | None = None
    tier2: ModelConfig | None = None

    @model_validator(mode="after")
    def _at_least_one_tier(self) -> ModelProfile:
        if self.tier1 is None and self.tier2 is None:
            raise ValueError(f"profile {self.name} defines no model tier")
        return self


# --------------------------------------------------------------------------- LLM output contract


class EvidenceQuote(BaseModel):
    field: str
    quote: str


class LLMSectionAssessment(BaseModel):
    evidence: list[EvidenceQuote] = []
    note: str = ""
    status: SectionStatus
    confidence: float = Field(default=0.5)

    @field_validator("confidence")
    @classmethod
    def _clamp(cls, value: float) -> float:
        return min(1.0, max(0.0, value))


class LLMAssessment(BaseModel):
    """What the model returns: one assessment per policy section, keyed by section id."""

    sections: dict[str, LLMSectionAssessment]
    guidance_applied: list[str] = []
    rationale: str = ""
    overall_confidence: float = 0.5

    @field_validator("overall_confidence")
    @classmethod
    def _clamp(cls, value: float) -> float:
        return min(1.0, max(0.0, value))


# --------------------------------------------------------------------------- agent results


class EvidenceSpan(BaseModel):
    section_id: str
    field: str
    start: int
    end: int
    text: str  # always the raw substring posting.<field>[start:end]
    match_type: MatchType


class SectionResult(BaseModel):
    section_id: str
    status: SectionStatus
    note: str = ""
    confidence: float = 0.5
    spans: list[EvidenceSpan] = []
    dropped_quotes: list[str] = []
    downgraded: bool = False  # MATCH without any verified quote -> INSUFFICIENT


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, other: Usage) -> Usage:
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cached_tokens=self.cached_tokens + other.cached_tokens,
            cost_usd=round(self.cost_usd + other.cost_usd, 8),
        )


class TraceStep(BaseModel):
    name: str
    started_at: str
    duration_ms: int = 0
    input_summary: str = ""
    output_summary: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    error: str | None = None


class TierOutcome(BaseModel):
    """The result of one model tier: section results after evidence checks, and its label."""

    tier: int
    model: str
    label: Label
    sections: list[str]
    section_results: list[SectionResult]
    rationale: str
    guidance_applied: list[str] = []
    model_confidence: float
    usage: Usage = Usage()
    repaired: bool = False
    quotes_dropped: int = 0
    quotes_fuzzy: int = 0
    downgrades: int = 0
    raw_output: dict | None = None  # the validated model JSON, kept for section-scoped relabels


class AgentResult(BaseModel):
    """The API output contract. The first seven fields are the assignment's required schema."""

    job_id: str
    label: Label | None
    policy_sections: list[str] = []
    evidence: list[str] = []
    rationale: str = ""
    confidence: float | None = None
    policy_version: str

    evidence_spans: list[EvidenceSpan] = []
    section_results: list[SectionResult] = []
    guidance_applied: list[str] = []
    model_profile: str
    tier_used: int | None = None
    models_used: list[str] = []
    tier1_label: Label | None = None
    usage: Usage = Usage()
    latency_ms: int = 0
    status: Literal["DONE", "FAILED"] = "DONE"
    baseline_p: float | None = None
    escalation_reason: str | None = None
    truncated: bool = False
    error: str | None = None
    trace: list[TraceStep] = []
