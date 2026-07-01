"""``GnosisState`` — LangGraph state schema for the Gnosis research pipeline.

Slice 4.3 introduces the minimum set of keys the SCOPE stage needs to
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

Later slices append their own keys (``search_results``, ``draft``,
``critique``, ``final``, etc.) — kept out of Slice 4.3 to avoid dead
state fields.

Design notes:

* The container is a plain ``TypedDict(total=False)`` so LangGraph node
  functions can return partial dicts and the graph runtime merges them
  in per the field reducers.
* ``error_log`` uses ``operator.add`` as a LangGraph reducer so parallel
  stage-error paths (Slice 4.6+) merge cleanly.
* We do **not** carry the ORM ``ResearchThread`` row here — persistence
  is handled by the node's session boundary. The thread_id string is
  the sole cross-node link.
"""

from __future__ import annotations

import operator
import uuid
from typing import Annotated, TypedDict

from rigpa_gnosis.pipeline.schemas import ResearchScope

__all__ = ["GnosisState", "new_initial_state"]


class GnosisState(TypedDict, total=False):
    """LangGraph state for the Gnosis research pipeline.

    All keys are optional (``total=False``) because individual nodes
    populate only what they produce. Slice 4.3 populates
    ``thread_id`` / ``raw_query`` at graph-construction time and
    ``scope`` / ``current_stage`` at SCOPE completion.
    """

    # --- session identity -------------------------------------------------
    thread_id: str

    # --- input ------------------------------------------------------------
    raw_query: str

    # --- SCOPE stage output ----------------------------------------------
    scope: ResearchScope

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
    )
