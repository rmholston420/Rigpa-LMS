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
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

__all__ = [
    "DEFAULT_EPISTEMIC_BUDGET",
    "DEFAULT_TIME_BUDGET_SECONDS",
    "PlanOutput",
    "ResearchScope",
    "SearchResult",
    "SubTask",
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
