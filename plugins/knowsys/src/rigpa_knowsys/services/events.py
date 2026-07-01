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
NOTE_CREATED_TOPIC: str = "knowsys.note.created"

# Consumed topic (produced by APEX in Phase 5). Kept as a constant here
# so Slice 2.12 tests and plugin wiring share a single source of truth
# and any typo becomes a static lookup failure rather than a silent miss.
APEX_INTENTION_UPDATED_TOPIC: str = "apex.intention.updated"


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


# ---------------------------------------------------------------------------
# knowsys.note.created — Slice 2.12 §4 line 540.
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NoteCreatedPayload:
    """Fields emitted with :data:`NOTE_CREATED_TOPIC` per Slice 2.12 spec.

    Emitted by the Knowsys LMS-loop event handler after a Note is
    persisted in response to an ``apex.intention.updated`` event.

    Attributes:
        note_id: Primary key of the newly created ``Note`` row.
        note_type: Concrete ``notes.type`` value ("insight" for the LMS
            loop, always lowercase per the model doc).
        para_folder: PARA folder the note landed in ("00-inbox" for the
            LMS loop; kept in the payload so subscribers can filter
            without an extra DB lookup).
        source_topic: The topic that triggered creation. Populated for
            the LMS loop with ``apex.intention.updated``; other producers
            (e.g. future MCP ``create_note`` echoes) may set their own
            origin string.
        external_ref: Dedup / cross-domain reference. For the LMS loop
            this is the triggering ``intention_id``; ``None`` when the
            note has no external origin.
    """

    note_id: uuid.UUID
    note_type: str
    para_folder: str
    source_topic: str
    external_ref: str | None


async def publish_note_created(payload: NoteCreatedPayload) -> None:
    """Publish :data:`NOTE_CREATED_TOPIC` with ``payload`` on the shared bus.

    ``EventBus.publish`` swallows handler exceptions internally, so callers
    do not need a try/except around this. Structured logging happens inside
    the bus.
    """
    bus = get_event_bus()
    await bus.publish(NOTE_CREATED_TOPIC, asdict(payload))


__all__ = [
    "APEX_INTENTION_UPDATED_TOPIC",
    "INGEST_COMPLETED_TOPIC",
    "NOTE_CREATED_TOPIC",
    "NOTE_LINKED_TOPIC",
    "IngestCompletedPayload",
    "NoteCreatedPayload",
    "NoteLinkedPayload",
    "publish_ingest_completed",
    "publish_note_created",
    "publish_note_linked",
]
