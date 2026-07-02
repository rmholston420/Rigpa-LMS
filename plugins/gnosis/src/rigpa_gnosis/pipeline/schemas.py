"""Pydantic schemas produced by Gnosis research pipeline stages.

Slice 4.3 defines :class:`ResearchScope`, the frozen output of the SCOPE
stage. It carries the refined query, 2–6 sub-questions, epistemic + time
budgets, domain tags, and a canonical ``scope_hash`` derived from the
other fields.

The ``scope_hash`` is computed by hashing a canonical JSON serialisation
of the model excluding the hash itself. Two identical inputs to SCOPE
therefore produce identical hashes — a property tested end-to-end in
``tests/stages/test_scope.py``.

Slice 4.4 adds :class:`SubTask`, :class:`PlanOutput`, and
:class:`SearchResult` — the SEARCH-stage contract (see
``phase-04-gnosis-plugin.md`` §4.D).

Later slices append sibling schemas (``Synthesis``, ``Critique``, etc.)
as their stages land.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

__all__ = [
    "DEFAULT_EPISTEMIC_BUDGET",
    "DEFAULT_TIME_BUDGET_SECONDS",
    "Claim",
    "ClaimEdge",
    "ClaimRelation",
    "ClaimValidationResult",
    "CritiqueNote",
    "CritiqueRecommendation",
    "CritiqueReport",
    "PlanOutput",
    "ReportSection",
    "ResearchReport",
    "ResearchScope",
    "SearchResult",
    "SubTask",
    "SynthesisOutput",
    "ValidationReport",
]


#: Default LLM-call cap for a research thread. Advisory in Slice 4.3;
#: enforced by the APEX Intention-budget aggregator in Slice 4.11+.
DEFAULT_EPISTEMIC_BUDGET: int = 8

#: Default wall-clock cap (seconds) for a research thread. Advisory in
#: Slice 4.3; enforced by the graph timeout wrapper in Slice 4.8+.
DEFAULT_TIME_BUDGET_SECONDS: int = 120


class ResearchScope(BaseModel):
    """Frozen output of the SCOPE stage.

    Consumed by downstream stages (SEARCH reads ``sub_questions``,
    SYNTHESIZE reads ``refined_query`` + ``domain_tags``) and pinned to
    the research thread via ``scope_hash`` (stored in ``research_stages``
    and echoed in every ``gnosis.research.stage_complete`` envelope for
    the thread).

    Attributes:
        refined_query: The cleaned, unambiguous restatement of
            ``raw_query`` produced by the SCOPE prompt.
        sub_questions: 2–6 focused sub-questions that partition the
            problem. SEARCH allocates a query budget per entry.
        epistemic_budget: Cap on LLM calls the thread may make. Slice
            4.3 treats this as advisory; APEX enforcement lands in Slice
            4.11 (see :data:`DEFAULT_EPISTEMIC_BUDGET`). TODO(slice-4.11).
        time_budget_seconds: Wall-clock cap for the thread. Advisory in
            Slice 4.3; graph-level timeout lands in Slice 4.8.
            TODO(slice-4.8).
        domain_tags: Non-empty list of short topical tags (e.g.
            ``["dzogchen", "phenomenology"]``). Consumers can filter
            candidate documents by tag overlap.
        scope_hash: Canonical ``sha256`` of the other fields. Computed
            in :py:meth:`_finalize_hash` — callers should not set it
            manually.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    refined_query: str = Field(min_length=1, max_length=2000)
    sub_questions: list[str] = Field(min_length=2, max_length=6)
    epistemic_budget: int = Field(
        default=DEFAULT_EPISTEMIC_BUDGET,
        ge=1,
        le=32,
        description=(
            "Cap on LLM calls for the thread. Advisory in Slice 4.3; "
            "enforcement lands in Slice 4.11 with APEX Intention budgets."
        ),
    )
    time_budget_seconds: int = Field(
        default=DEFAULT_TIME_BUDGET_SECONDS,
        ge=1,
        le=600,
    )
    domain_tags: list[str] = Field(min_length=1, max_length=16)
    scope_hash: str = Field(
        default="",
        description=(
            "sha256 hex of the other fields. Computed in the "
            "after-validator; do not set manually."
        ),
    )

    # ------------------------------------------------------------------
    # canonical hash
    # ------------------------------------------------------------------

    @model_validator(mode="after")
    def _finalize_hash(self) -> Self:
        """Compute ``scope_hash`` from the frozen non-hash fields.

        Uses a stable JSON serialisation (``sort_keys=True``) so byte-
        identical inputs produce byte-identical digests. Runs **once**
        at construction because ``model_config.frozen=True``.

        Callers who leave ``scope_hash=""`` get the computed value. If a
        caller passes a non-empty ``scope_hash`` that does not match the
        computed digest, we overwrite it — this keeps the hash a pure
        derived field with a single source of truth. Deserialisation
        round-trips are handled because pydantic re-runs the validator
        on the round-tripped model and lands on the same digest.
        """
        payload = self.model_dump(exclude={"scope_hash"})
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()

        # frozen=True → use object.__setattr__ to install the derived hash.
        # This is the pydantic-v2 idiom for computed fields on a frozen model
        # when the value is data-dependent (a plain @computed_field wouldn't
        # serialise via model_dump the way we need for the outbox event).
        object.__setattr__(self, "scope_hash", digest)
        return self


# ---------------------------------------------------------------------------
# SEARCH stage — Slice 4.4 (phase-04-gnosis-plugin.md §4.D)
# ---------------------------------------------------------------------------


class SubTask(BaseModel):
    """One planner-emitted research sub-task assigned to a subagent.

    Attributes:
        id: Stable identifier the planner emits (``task_1``, ``task_2``
            …). Preserved so ``depends_on`` can reference siblings.
        question: Concrete, independently searchable sub-question. The
            subagent's OODA loop is anchored to this string.
        execution_type: ``parallel`` runs alongside its siblings;
            ``sequential`` waits for ``depends_on`` to finish first.
        effort: Per-subtask effort budget (``low`` / ``medium`` /
            ``high``); the supervisor maps this to a max-iteration cap.
        depends_on: List of sibling ``id`` values that must complete
            before this subtask runs.
        assigned_to: Slot id (``subagent_0``, ``subagent_1``, …). Set
            by the supervisor at dispatch time; the planner may leave
            this empty.
        status: One of ``pending`` / ``running`` / ``complete`` /
            ``error``. Slice 4.4 only exercises the pending/complete
            transitions in tests; the supervisor writes the rest.
        source_categories: Which category buckets the subagent may
            search (``web``, ``knowsys``, ``memory``, ``scholar``, …).
            Slice 4.4 restricts this to the SEARCH-stage fan-out arms.
        search_queries: Planner-seeded query strings the subagent's
            OODA loop uses to bootstrap. Capped at 5 upstream.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=32)
    question: str = Field(min_length=1, max_length=1000)
    execution_type: str = Field(default="parallel", pattern=r"^(parallel|sequential)$")
    effort: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    depends_on: list[str] = Field(default_factory=list)
    assigned_to: str = Field(default="")
    status: str = Field(default="pending", pattern=r"^(pending|running|complete|error)$")
    source_categories: list[str] = Field(default_factory=lambda: ["web"])
    search_queries: list[str] = Field(default_factory=list, max_length=5)


class PlanOutput(BaseModel):
    """Structured output of the PLAN sub-stage (nested inside SEARCH).

    The planner LLM emits one JSON object matching this schema; the
    PLAN node validates it via pydantic and hands the ``subtasks`` list
    to the supervisor. Slice 4.4 keeps this frozen so downstream stages
    (SEARCH supervisor, SYNTHESIZE) can rely on the shape.

    Attributes:
        effort_level: Overall query complexity (``low`` / ``medium`` /
            ``high``); the supervisor maps this to a concurrency cap.
        subtasks: 1–8 decomposed sub-questions, each :class:`SubTask`.
        max_iterations_per_subagent: Advisory cap the supervisor uses
            when it dispatches subagents.
        active_subagent_count: Number of concurrent subagents the
            supervisor may run. Bounded by ``effort_level``.
    """

    model_config = ConfigDict(extra="forbid")

    effort_level: str = Field(default="medium", pattern=r"^(low|medium|high)$")
    subtasks: list[SubTask] = Field(min_length=1, max_length=8)
    max_iterations_per_subagent: int = Field(default=6, ge=1, le=32)
    active_subagent_count: int = Field(default=2, ge=1, le=8)


class SearchResult(BaseModel):
    """One de-duplicated result from the SEARCH stage fan-out.

    Slice 4.D §acceptance criteria call for SEARCH to return results
    from ≥2 sources (Knowsys MCP + open-web MCP) after Slice 4.M wires
    the real MCP endpoints. Slice 4.4 lands the schema + supervisor
    scaffolding with stubbed arms so downstream stages have a stable
    contract to consume.

    Attributes:
        result_id: Stable identifier (URL-derived hash in practice) so
            downstream stages can dedupe across replays.
        source: Which arm emitted the result (``open_web`` / ``knowsys``
            / ``memory``). Consumers filter and weight on this.
        url: Canonical URL for the retrieved document; ``"knowsys://"``
            or ``"memory://"`` URIs for internal arms.
        title: Short display title (≤300 chars).
        snippet: The passage the subagent will later synthesise from.
            Capped at 6000 chars to keep the LangGraph state cheap.
        relevance_score: Cosine-ish similarity between the query and
            the snippet. Fail-open at 0.0 when the embedding backend is
            unavailable.
        credibility_score: Source-quality score from the credibility
            heuristic (Slice 4.7+). Advisory in Slice 4.4.
        retrieved_at: Wall-clock timestamp of retrieval (ISO-8601 UTC).
        raw_embedding: Optional embedding vector cached alongside the
            snippet so the SYNTHESIZE / VALIDATE stages can reuse it
            without a second embed call.
    """

    model_config = ConfigDict(extra="forbid")

    result_id: str = Field(min_length=1, max_length=128)
    source: str = Field(pattern=r"^(open_web|knowsys|memory)$")
    url: str = Field(min_length=1, max_length=2048)
    title: str = Field(default="", max_length=300)
    snippet: str = Field(default="", max_length=6000)
    relevance_score: float = Field(default=0.0, ge=0.0, le=1.0)
    credibility_score: float = Field(default=0.0, ge=0.0, le=1.0)
    retrieved_at: str = Field(default="", description="ISO-8601 UTC")
    raw_embedding: list[float] | None = Field(default=None)


class Claim(BaseModel):
    """One structured factual claim produced by the SYNTHESIZE stage.

    Each claim carries a canonical :class:`~rigpa.protocols.provenance\
.ProvenanceRecord` copied from the underlying
    :class:`SearchResult`, plus the pre-computed ``claim_embedding``
    so the VALIDATE stage (Slice 4.6) can run its cosine gate without a
    second embed call. ``citation_index`` is 1-based to match the
    inline ``[N]`` markers in :attr:`SynthesisOutput.synthesis_prose`.

    ``Claim`` is intentionally *not* re-exported from
    ``rigpa.protocols`` — only :class:`ProvenanceRecord` is a kernel-
    level contract. This preserves ADR-007's plugin isolation while
    still letting Phase-6 Forge consume provenance metadata.
    """

    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=300)
    # ``provenance`` is a :class:`~rigpa.protocols.provenance.\
    # ProvenanceRecord` at runtime. Typed as ``Any`` in the schema to
    # avoid a hard import from the kernel protocols layer at schema
    # definition time (keeps ``schemas.py`` importable in isolation
    # for unit tests). Runtime callers construct the field with a real
    # ``ProvenanceRecord`` instance; pydantic v2 with
    # ``arbitrary_types_allowed=True`` accepts it as-is.
    provenance: Any
    claim_embedding: list[float] = Field(default_factory=list)
    citation_index: int = Field(ge=1, le=999)


class SynthesisOutput(BaseModel):
    """Structured output of the SYNTHESIZE stage.

    Pinned to the research thread via ``synthesis_hash`` so replays
    can detect when synthesis drifted (e.g. temperature bumped in a
    later gateway config). Consumed by VALIDATE (Slice 4.6),
    CRITIQUE (Slice 4.7), and DELIVER (Slice 4.8).

    ``citation_list`` is deduplicated URLs in insertion order —
    ``citation_index`` in each :class:`Claim` is a 1-based index into
    this list.
    """

    model_config = ConfigDict(extra="forbid")

    thread_id: str = Field(min_length=1, max_length=64)
    synthesis_prose: str = Field(default="", max_length=1500)
    claims: list[Claim] = Field(default_factory=list)
    citation_list: list[str] = Field(default_factory=list)
    synthesis_hash: str = Field(min_length=1, max_length=64)

    @model_validator(mode="after")
    def _check_citation_indices(self) -> Self:
        """Every claim's citation_index must be a valid list position."""
        n = len(self.citation_list)
        for claim in self.claims:
            if not 1 <= claim.citation_index <= max(n, 1):
                raise ValueError(
                    f"claim {claim.claim_id!r} citation_index="
                    f"{claim.citation_index} out of range (1..{n})"
                )
        return self

    @classmethod
    def compute_hash(cls, thread_id: str, prose: str, citations: list[str]) -> str:
        """Return the deterministic synthesis_hash for a given payload."""
        payload = json.dumps(
            {"tid": thread_id, "prose": prose, "cites": citations},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# VALIDATE stage — Slice 4.6 (phase-04-gnosis-plugin.md §4.F)
# ---------------------------------------------------------------------------


class ClaimValidationResult(BaseModel):
    """Per-claim outcome of the VALIDATE stage (Slice 4.6).

    Three checks contribute to ``validated``:

    * ``cosine_similarity`` \u2014 claim embedding vs. best-matching cited
      evidence embedding. Below the configured threshold (default 0.65)
      the claim fails the corroboration check unless multi-source
      corroboration lifts it.
    * ``corroborating_sources`` \u2014 count of *independent domains*
      supporting the claim (parsed from ``ProvenanceRecord.source_url``
      via ``urlparse().netloc``, stripping ``www.``). Internal
      ``knowsys://`` / ``memory://`` URIs count as their own pseudo-
      domain. Must be \u2265 2 for the multi-source check.
    * ``contradiction_score`` \u2014 cosine similarity between the claim
      embedding and a re-embedding of ``"This is false: " + text``.
      Values > 0.85 mark the synthesis as internally incoherent.

    ``claim_id`` is typed ``str`` (not ``uuid.UUID``) to stay aligned
    with :class:`Claim.claim_id` (Slice 4.5 chose ``uuid.uuid4().hex``
    strings; see ``phase-04-reconciliation.md`` \u00a7Slice 4.5 addendum).
    """

    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1, max_length=64)
    cosine_similarity: float = Field(ge=-1.0, le=1.0)
    corroborating_sources: int = Field(ge=0)
    contradiction_score: float = Field(ge=-1.0, le=1.0)
    validated: bool
    rejection_reason: str | None = Field(default=None, max_length=200)


class ValidationReport(BaseModel):
    """Aggregate VALIDATE-stage output (Slice 4.6).

    Consumed by CRITIQUE (Slice 4.7 \u2014 re-evaluates gate after
    adversarial review) and DELIVER (Slice 4.8 \u2014 attaches to
    :class:`ResearchReport`).

    ``gate_passed`` is the ADR-030 5% confidence gate: fails when
    ``failed_claims / total_claims > 0.05``; if ``total_claims < 20``
    the absolute threshold is 1 failed claim (zero tolerance below
    twenty).

    ``thread_id`` is typed ``str`` to match :class:`SynthesisOutput`.
    """

    model_config = ConfigDict(extra="forbid")

    thread_id: str = Field(min_length=1, max_length=64)
    total_claims: int = Field(ge=0)
    failed_claims: int = Field(ge=0)
    rejection_fraction: float = Field(ge=0.0, le=1.0)
    gate_passed: bool
    claim_results: list[ClaimValidationResult] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_failed_le_total(self) -> Self:
        """``failed_claims`` cannot exceed ``total_claims``."""
        if self.failed_claims > self.total_claims:
            raise ValueError(
                f"failed_claims ({self.failed_claims}) > total_claims "
                f"({self.total_claims})"
            )
        return self


# ---------------------------------------------------------------------------
# CRITIQUE stage — Slice 4.7 (phase-04-gnosis-plugin.md §4.G)
# ---------------------------------------------------------------------------


#: Frozen recommendation vocabulary. ``accept`` leaves the claim
#: untouched; ``weaken`` softens phrasing (Slice 4.8 delivery step
#: applies the transform); ``reject`` demotes ``validated=True`` claims
#: to ``validated=False`` and forces the 5%-gate re-evaluation.
CritiqueRecommendation = Literal["accept", "weaken", "reject"]


class CritiqueNote(BaseModel):
    """Per-claim adversarial-review outcome (Slice 4.7).

    Produced by the CRITIQUE stage's LLM call. Every ``Claim`` in the
    ``SynthesisOutput`` gets exactly one ``CritiqueNote`` \u2014 the
    CRITIQUE node fills in defaults (``accept``, ``challenge_strength=0.0``,
    empty ``counter_argument``) when the model omits a claim so
    downstream consumers always see a complete matrix.

    ``claim_id`` is typed ``str`` (not ``uuid.UUID``) to align with
    :class:`Claim.claim_id` (Slice 4.5 chose ``uuid.uuid4().hex``
    strings).
    """

    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1, max_length=64)
    challenge_strength: float = Field(ge=0.0, le=1.0)
    counter_argument: str = Field(default="", max_length=2000)
    recommendation: CritiqueRecommendation = "accept"


class CritiqueReport(BaseModel):
    """Aggregate CRITIQUE-stage output (Slice 4.7).

    Consumed by DELIVER (Slice 4.8 \u2014 attaches to
    :class:`ResearchReport`) and the graph runner (reads
    ``post_critique_gate_passed`` to decide whether to halt with
    ``failure_mode="critique_escalation"``).

    ``humility_caveat`` is populated when the LOGOSQueryService lookup
    for ``research.epistemic_humility`` returns non-empty text and the
    LLM judged the topic to warrant a caveat. ``None`` on the default
    path so DELIVER can skip the caveat block cleanly.
    """

    model_config = ConfigDict(extra="forbid")

    thread_id: str = Field(min_length=1, max_length=64)
    critique_notes: list[CritiqueNote] = Field(default_factory=list)
    humility_caveat: str | None = Field(default=None, max_length=2000)
    post_critique_gate_passed: bool


# ---------------------------------------------------------------------------
# ARGUMENT GRAPH (Layer 3) — Slice C.3
# ---------------------------------------------------------------------------


#: Frozen relation vocabulary for a directed claim→claim edge. ``supports``
#: means the source claim provides evidence for the target; ``contradicts``
#: means the source claim opposes the target; ``refines`` means the source
#: claim narrows / qualifies the target without opposing it.
ClaimRelation = Literal["supports", "contradicts", "refines"]


class ClaimEdge(BaseModel):
    """One directed relationship between two finalised claims (Slice C.3).

    Produced by the post-synthesis ARGUE stage, which asks the LLM to
    identify directed relationships among the *final* claim set only.
    Edges whose endpoints are not present in the claim set are dropped
    before the edge list reaches this schema, so consumers can assume
    both ``source_claim_id`` and ``target_claim_id`` reference real
    claims in the same :class:`ResearchReport`.

    ``rationale`` is an optional one-line justification the model may
    emit; it is ``None`` when the model omits it or the extraction
    degrades gracefully.
    """

    model_config = ConfigDict(extra="forbid")

    source_claim_id: str = Field(min_length=1, max_length=64)
    target_claim_id: str = Field(min_length=1, max_length=64)
    relation: ClaimRelation
    rationale: str | None = Field(default=None, max_length=500)


# ---------------------------------------------------------------------------
# DELIVER stage — Slice 4.9 (phase-04-gnosis-plugin.md §4.H)
# ---------------------------------------------------------------------------


class ReportSection(BaseModel):
    """One section of a :class:`ResearchReport` (Slice 4.9).

    The DELIVER stage groups validated claims into sections keyed by
    ``ResearchScope.sub_questions`` (one section per sub-question) so
    consumers can render the report question-by-question. ``prose``
    is a short human-readable paragraph assembled from the section's
    claim texts; ``claims`` carries the same :class:`Claim` instances
    (with :class:`~rigpa.protocols.provenance.ProvenanceRecord`
    attached) so downstream renderers can build inline ``[N]``
    citation markers.

    Slice 4.9 uses a deterministic pure-Python assembly path — no LLM
    call — because §4.H acceptance criterion #1 only requires
    "non-empty sections", not a polished narrative. A future slice
    (or Slice 4.M) can port the ``uia-research-agent`` report_writer
    prompt without changing this schema.
    """

    model_config = ConfigDict(extra="forbid")

    heading: str = Field(min_length=1, max_length=300)
    prose: str = Field(default="", max_length=4000)
    claims: list[Claim] = Field(default_factory=list)


class ResearchReport(BaseModel):
    """Final DELIVER-stage output for one research thread (Slice 4.9).

    ``ResearchReport`` is the API response body returned to the HTTP
    caller and the payload persisted to ``research_stages`` (stage=
    ``DELIVER``). It carries the full audit trail: the frozen scope,
    every validated claim with its
    :class:`~rigpa.protocols.provenance.ProvenanceRecord`, the
    validation report (so consumers can inspect which claims were
    demoted by the 5%-gate), and the critique report (so consumers can
    see which claims the adversarial reviewer flagged).

    ``knowsys_note_id`` is ``None`` in Slice 4.9 — the Knowsys MCP
    write-back lands with Slice 4.10 (debt D29). Consumers must treat
    ``None`` as "write-back not yet attempted"; Slice 4.10 will
    additionally distinguish ``None`` = "attempted, failed non-fatally"
    per spec §4.H "risk" note (the write-back must be non-fatal).

    Slice 4.9 aligns ``thread_id`` with :class:`SynthesisOutput.\
thread_id` (str, not ``uuid.UUID``) to keep the pipeline state internally
    consistent — the spec's ``uuid.UUID`` typing was aspirational when
    Slice 4.3 chose 64-char strings for the checkpointer key.
    """

    model_config = ConfigDict(extra="forbid")

    thread_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=500)
    executive_summary: str = Field(default="", max_length=4000)
    sections: list[ReportSection] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    critique_report: CritiqueReport
    validation_report: ValidationReport
    scope: ResearchScope
    knowsys_note_id: str | None = Field(default=None, max_length=64)
    completed_at: datetime
    #: Directed claim→claim argument graph produced by the ARGUE stage
    #: (Slice C.3). Empty when the extraction is disabled, degrades, or
    #: finds no relationships worth surfacing. Additive: pre-C.3 consumers
    #: that ignore this field keep working unchanged.
    claim_edges: list[ClaimEdge] = Field(default_factory=list)
