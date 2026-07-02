"""Publish mock Gnosis research events onto the shared EventBus (test/dev only).

The Magi plugin subscribes to ``gnosis.research.started`` /
``gnosis.research.stage_complete`` (Slice 5.7) but the real producer is the
Gnosis plugin (Phase 4). These helpers construct the REAL kernel payloads
from ``rigpa.protocols.events.gnosis.v1`` — so the mock stays faithful to the
frozen contract, ``extra="forbid"`` catches drift — dump them to JSON, and
publish them exactly as the durable relay would. No production code imports
this module.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime

from rigpa.core.events import get_event_bus
from rigpa.protocols.events.gnosis.v1 import ResearchStartedPayload, StageCompletePayload

from rigpa_magi.subscribers.gnosis import (
    RESEARCH_STAGE_COMPLETE_TOPIC,
    RESEARCH_STARTED_TOPIC,
)

__all__ = [
    "publish_research_started",
    "publish_stage_complete",
]


def _scope_hash(thread_id: str) -> str:
    """Deterministic 64-char hex digest satisfying the ``scope_hash`` pattern."""
    return hashlib.sha256(thread_id.encode()).hexdigest()


async def publish_research_started(
    thread_id: str, raw_query: str, user_id: str = ""
) -> None:
    """Publish a ``gnosis.research.started`` envelope for ``thread_id``.

    Seeds the Magi evidence cache with ``raw_query`` (the text used for
    keyword matching); the entry is not yet eligible until a matching
    :func:`publish_stage_complete` fires.
    """
    payload = ResearchStartedPayload(
        thread_id=thread_id,
        raw_query=raw_query,
        user_id=user_id,
        emitted_at=datetime.now(UTC),
    )
    await get_event_bus().publish(RESEARCH_STARTED_TOPIC, payload.model_dump(mode="json"))


async def publish_stage_complete(
    thread_id: str,
    *,
    result_count: int | None = None,
    stage: str = "DELIVER",
    scope_hash: str | None = None,
) -> None:
    """Publish a ``gnosis.research.stage_complete`` envelope for ``thread_id``.

    Marks the seeded cache entry ready. ``scope_hash`` defaults to a
    deterministic digest of ``thread_id`` so the frozen payload's 64-char hex
    constraint is satisfied without the caller supplying one.
    """
    payload = StageCompletePayload(
        thread_id=thread_id,
        scope_hash=scope_hash or _scope_hash(thread_id),
        stage=stage,  # type: ignore[arg-type]  # Literal narrowed by the model
        emitted_at=datetime.now(UTC),
        result_count=result_count,
    )
    await get_event_bus().publish(RESEARCH_STAGE_COMPLETE_TOPIC, payload.model_dump(mode="json"))
