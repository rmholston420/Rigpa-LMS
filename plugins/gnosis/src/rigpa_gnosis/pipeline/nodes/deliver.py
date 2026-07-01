"""DELIVER stage — pipeline terminus (Slice 4.8 stub; Slice 4.9 fleshes out).

Slice 4.8 wires the six-node ``StateGraph`` and needs a real terminal
node to route to. This stub is intentionally minimal so the graph-runner
tests can assert end-to-end reachability without pulling in Knowsys MCP,
Qdrant, or the ``ResearchReport`` schema — all of which land in Slice 4.9
per phase-04 §4.H.

Contract kept stable for §4.H:

* Reads ``synthesis`` / ``validation`` / ``critique`` from ``GnosisState``.
* Sets ``current_stage="DELIVER"`` on the outgoing delta so callers /
  checkpoint inspectors can tell the pipeline reached the terminus.
* Emits ``gnosis.research.stage_complete`` with ``stage="DELIVER"``.
* Does **not** yet populate ``final`` / ``knowsys_note_id`` — those keys
  arrive with the Slice 4.9 ``ResearchReport`` payload.

Spec references:
* §4.H (lines 403–440) — full DELIVER capability.
* §4.G (line 399) — checkpoint expectation the Slice 4.8 graph honours.
"""

from __future__ import annotations

import logging
from typing import Any

from rigpa_gnosis.pipeline.state import GnosisState
from rigpa_gnosis.services.events import publish_stage_complete

__all__ = ["run_deliver", "DeliverNodeError"]

log = logging.getLogger(__name__)


class DeliverNodeError(RuntimeError):
    """Raised when DELIVER cannot even record its stub completion.

    Slice 4.8 only trips this if ``synthesis`` is missing (which means
    the graph is malformed — SYNTHESIZE didn't run). Slice 4.9 will
    broaden the error taxonomy for Knowsys / Qdrant failures.
    """


async def run_deliver(
    state: GnosisState,
    *,
    publish_event: bool = True,
) -> dict[str, Any]:
    """Slice 4.8 DELIVER stub.

    Marks the pipeline complete and emits ``stage_complete``. Returns a
    partial state delta with ``current_stage="DELIVER"``. Slice 4.9
    replaces the body with the full ``ResearchReport`` assembly + the
    Knowsys writeback + the ``gnosis.embedding.ready`` event.
    """

    synthesis = state.get("synthesis")
    if synthesis is None:
        raise DeliverNodeError(
            "DELIVER stage entered without a SYNTHESIZE output — "
            "graph wiring is malformed."
        )

    thread_id = state.get("thread_id")
    claim_count = len(synthesis.claims) if synthesis is not None else 0

    log.info(
        "gnosis.deliver.stub_complete",
        extra={
            "thread_id": str(thread_id) if thread_id else None,
            "claim_count": claim_count,
        },
    )

    if publish_event and thread_id is not None:
        try:
            await publish_stage_complete(
                thread_id=thread_id,
                stage="DELIVER",
                result_count=claim_count,
            )
        except Exception:  # noqa: BLE001 — event bus is best-effort
            log.warning(
                "gnosis.deliver.stage_complete_publish_failed",
                extra={"thread_id": str(thread_id)},
                exc_info=True,
            )

    return {"current_stage": "DELIVER"}
