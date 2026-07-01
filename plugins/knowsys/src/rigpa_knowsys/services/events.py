"""Knowsys event constants and publisher shims.

Slice 2.4 introduced ``knowsys.ingest.completed`` and Slice 2.6 adds
``knowsys.note.linked``. The kernel already provides a shared in-process
:class:`~rigpa.core.events.EventBus` via
:func:`~rigpa.core.events.get_event_bus`, so Knowsys does not roll its own
bus. This module exists to:

* Centralise event topic names so tests import a constant instead of
  hard-coding string literals in many places.
* Provide typed publish shims around the untyped kernel
  ``EventBus.publish(topic, payload)`` API.
* Freeze the payload schemas described in Phase 2 §4 lines 311 (ingest)
  and 379 (wikilink):

  * ``knowsys.ingest.completed``: ``{job_id, note_id, title, content_hash,
    ingest_duration_ms}``
  * ``knowsys.note.linked``: ``{source_note_id, target_note_id,
    anchor_text, is_broken}``
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass

from rigpa.core.events import get_event_bus

# ---------------------------------------------------------------------------
# Topic constant
# ---------------------------------------------------------------------------

INGEST_COMPLETED_TOPIC: str = "knowsys.ingest.completed"
NOTE_LINKED_TOPIC: str = "knowsys.note.linked"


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


# ---------------------------------------------------------------------------
# knowsys.note.linked — Slice 2.6 §4 line 379.
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NoteLinkedPayload:
    """Fields emitted with :data:`NOTE_LINKED_TOPIC` per Slice 2.6 spec.

    Attributes:
        source_note_id: The note whose body contains the ``[[wikilink]]``.
        target_note_id: The resolved ``notes.id`` of the wikilink target,
            or ``None`` if the link is broken (target title not yet
            present in the vault).
        anchor_text: The display text of the wikilink (the alias after
            ``|`` when present, else the raw target).
        is_broken: ``True`` iff ``target_note_id is None``. Duplicated in
            the payload so consumers can filter without touching the DB.
    """

    source_note_id: uuid.UUID
    target_note_id: uuid.UUID | None
    anchor_text: str
    is_broken: bool


async def publish_note_linked(payload: NoteLinkedPayload) -> None:
    """Publish :data:`NOTE_LINKED_TOPIC` with ``payload`` on the shared bus.

    ``EventBus.publish`` swallows handler exceptions internally, so callers
    do not need a try/except around this. Structured logging happens inside
    the bus.
    """
    bus = get_event_bus()
    await bus.publish(NOTE_LINKED_TOPIC, asdict(payload))


__all__ = [
    "INGEST_COMPLETED_TOPIC",
    "NOTE_LINKED_TOPIC",
    "IngestCompletedPayload",
    "NoteLinkedPayload",
    "publish_ingest_completed",
    "publish_note_linked",
]
