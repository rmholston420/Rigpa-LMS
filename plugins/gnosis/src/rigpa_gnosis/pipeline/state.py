"""``GnosisState`` — LangGraph state schema for the Gnosis research pipeline.

Slice 4.3 introduced the minimum set of keys the SCOPE stage needs to
run and hand off to SEARCH:

* ``thread_id``: durable identifier for the research thread; also used
  as the key into ``research_threads`` / ``research_stages``.
* ``raw_query``: user input, unchanged.
* ``scope``: the :class:`~rigpa_gnosis.pipeline.schemas.ResearchScope`
  produced by SCOPE.
* ``current_stage``: the last stage that ran to completion, useful for
  resumption after a crash (Slice 4.4 wires SqliteSaver-style
  checkpointing).
* ``error_log``: append-only reducer collecting stage failures.

Slice 4.4 adds SEARCH-stage keys:

* ``plan``: :class:`PlanOutput` from the PLAN sub-stage.
* ``subtasks``: list[SubTask] the supervisor is dispatching (a subset of
  ``plan.subtasks`` with ``assigned_to`` filled in).
* ``all_sources``: append-only accumulator of every :class:`SearchResult`
  each subagent kept. Deduped by ``result_id`` before write-out.
* ``failed_urls``: session-wide "tar-pit" cache of URLs we already know
  are bad (fetch error, too short, low credibility, low relevance). Set
  is unordered so we merge via ``|=`` at the reducer level.
* ``source_degraded``: True if any SEARCH arm timed out; downstream
  stages can decide whether to proceed with partial results.

Later slices append their own keys (``draft``, ``critique``, ``final``,
etc.) — kept out of Slice 4.4 to avoid dead state fields.

Design notes:

* The container is a plain ``TypedDict(total=False)`` so LangGraph node
  functions can return partial dicts and the graph runtime merges them
  in per the field reducers.
* ``error_log`` and ``all_sources`` use ``operator.add`` as a LangGraph
  reducer so parallel subagent completions merge cleanly.
* ``failed_urls`` uses a set-union reducer so the tar-pit cache is
  monotonic across the SEARCH fan-out.
* We do **not** carry the ORM ``ResearchThread`` row here — persistence
  is handled by the node's session boundary. The thread_id string is
  the sole cross-node link.
"""

from __future__ import annotations

import operator
import uuid
from typing import Annotated, TypedDict

from rigpa_gnosis.pipeline.schemas import (
    CritiqueReport,
    PlanOutput,
    ResearchReport,
    ResearchScope,
    SearchResult,
    SubTask,
    SynthesisOutput,
    ValidationReport,
)

__all__ = ["GnosisState", "new_initial_state", "union_sets"]


def union_sets(left: set[str], right: set[str]) -> set[str]:
    """Set-union reducer for ``GnosisState.failed_urls``.

    LangGraph reducers must be pure, associative, and total; ``|`` on
    sets satisfies all three. Kept as a named callable so the annotation
    below reads clearly and tests can import it.
    """
    return (left or set()) | (right or set())


class GnosisState(TypedDict, total=False):
    """LangGraph state for the Gnosis research pipeline.

    All keys are optional (``total=False``) because individual nodes
    populate only what they produce. Slice 4.3 populates
    ``thread_id`` / ``raw_query`` at graph-construction time and
    ``scope`` / ``current_stage`` at SCOPE completion. Slice 4.4 adds
    the PLAN + SEARCH fields.
    """

    # --- session identity -------------------------------------------------
    thread_id: str

    # --- input ------------------------------------------------------------
    raw_query: str

    # --- SCOPE stage output ----------------------------------------------
    scope: ResearchScope

    # --- PLAN / SEARCH stage output (Slice 4.4) --------------------------
    plan: PlanOutput
    subtasks: list[SubTask]
    all_sources: Annotated[list[SearchResult], operator.add]
    failed_urls: Annotated[set[str], union_sets]
    source_degraded: bool

    # --- SYNTHESIZE stage output (Slice 4.5) -----------------------------
    #: The full structured synthesis. ``None``/absent until SYNTHESIZE
    #: completes. Consumed by VALIDATE (Slice 4.6) and DELIVER (Slice 4.8).
    synthesis: "SynthesisOutput"

    # --- VALIDATE stage output (Slice 4.6) -------------------------------
    #: Aggregate confidence-gate outcome. Absent until VALIDATE runs.
    #: Consumed by CRITIQUE (Slice 4.7) and DELIVER (Slice 4.8).
    validation: "ValidationReport"

    # --- CRITIQUE stage output (Slice 4.7) -------------------------------
    #: Aggregate adversarial-review outcome. Absent until CRITIQUE runs.
    #: Consumed by DELIVER (Slice 4.8) and the graph runner.
    critique: "CritiqueReport"

    # --- DELIVER stage output (Slice 4.9) --------------------------------
    #: The final :class:`~rigpa_gnosis.pipeline.schemas.ResearchReport`
    #: assembled by DELIVER. Absent until DELIVER runs. Consumed by the
    #: HTTP layer (returned as the API response body) and by graph-
    #: runner tests that assert end-to-end reachability.
    final: "ResearchReport"

    #: Short frozen tag identifying why the pipeline halted. Slice 4.6
    #: emits ``"confidence_gate_triggered"``; Slice 4.7 emits
    #: ``"critique_escalation"`` when adversarial demotion re-trips the
    #: 5% gate. Empty / absent on the happy path.
    failure_mode: str

    # --- control flow ----------------------------------------------------
    current_stage: str
    error_log: Annotated[list[str], operator.add]


def new_initial_state(raw_query: str, *, thread_id: str | None = None) -> GnosisState:
    """Construct a fresh initial :class:`GnosisState` for one research thread.

    Args:
        raw_query: The user's natural-language research question. Passed
            through verbatim to the SCOPE stage.
        thread_id: Explicit thread id (used by tests to make the ORM row
            deterministic). Defaults to a fresh UUIDv4 hex string.

    Returns:
        A ``GnosisState`` with ``thread_id`` and ``raw_query`` populated
        and ``current_stage="init"``.
    """
    return GnosisState(
        thread_id=thread_id or uuid.uuid4().hex,
        raw_query=raw_query,
        current_stage="init",
        error_log=[],
        all_sources=[],
        failed_urls=set(),
        source_degraded=False,
    )
