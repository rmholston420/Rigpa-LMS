"""Knowsys event constants and publisher shim (Phase 2 Slice 2.4).

Slice 2.4 emits a single event: ``knowsys.ingest.completed``. The kernel
already provides a shared in-process :class:`~rigpa.core.events.EventBus`
via :func:`~rigpa.core.events.get_event_bus`, so Knowsys does not roll its
own bus. This module exists to:

* Centralise the event topic name so tests import a constant instead of
  hard-coding ``"knowsys.ingest.completed"`` in six places.
* Provide :func:`publish_ingest_completed` as a typed convenience wrapper
  around the untyped kernel ``EventBus.publish(topic, payload)`` API.
* Freeze the payload schema described in Slice 2.4 §4 line 311:

    {job_id: UUID, note_id: UUID, title: str,
     content_hash: str, ingest_duration_ms: int}
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass

from rigpa.core.events import get_event_bus

# ---------------------------------------------------------------------------
# Topic constant
# ---------------------------------------------------------------------------

INGEST_COMPLETED_TOPIC: str = "knowsys.ingest.completed"


# ---------------------------------------------------------------------------
# Payload dataclass — frozen shape per Slice 2.4 §4 line 311.
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class IngestCompletedPayload:
    """Fields emitted with :data:`INGEST_COMPLETED_TOPIC`.

    Attributes:
        job_id: The ``NoteIngestJob.id`` that reached ``COMPLETED``.
        note_id: The ``Note.id`` that was written (either new or the
            deduped existing note when the SHA-256 already existed).
        title: The final note title after parsing.
        content_hash: SHA-256 hex digest of the raw upload bytes.
        ingest_duration_ms: Wall-clock ms from job creation to completion.
    """

    job_id: uuid.UUID
    note_id: uuid.UUID
    title: str
    content_hash: str
    ingest_duration_ms: int


async def publish_ingest_completed(payload: IngestCompletedPayload) -> None:
    """Publish :data:`INGEST_COMPLETED_TOPIC` with ``payload`` on the shared bus.

    ``EventBus.publish`` swallows handler exceptions internally, so
    callers do not need a try/except around this. Structured logging
    happens inside the bus.
    """
    bus = get_event_bus()
    await bus.publish(INGEST_COMPLETED_TOPIC, asdict(payload))


__all__ = [
    "INGEST_COMPLETED_TOPIC",
    "IngestCompletedPayload",
    "publish_ingest_completed",
]
