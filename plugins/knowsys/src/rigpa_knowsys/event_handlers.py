"""Knowsys event handlers (Slice 2.12 — LMS loop closure).

The kernel plugin loader discovers event handlers via the
``HasEventHandlers`` optional Protocol (``get_event_handlers() ->
dict[str, object]``). :class:`~rigpa_knowsys.plugin.KnowsysPlugin`
implements that method in Slice 2.12 by returning the mapping built
here.

Contract (Phase 02 spec §2.12 / ADR-045):

- Subscribe to :data:`APEX_INTENTION_UPDATED_TOPIC` = ``apex.intention.updated``.
- On receipt with ``source_trigger == "magi_reply"``, create a
  ``Note`` of ``type='insight'`` in ``para_folder='00-inbox'`` linking
  it to the triggering intention via ``notes.external_ref = intention_id``.
- Emit ``knowsys.note.created`` with the newly persisted note row.
- The handler is **idempotent**: if a row with matching
  ``external_ref`` already exists, no new row is inserted and no
  ``knowsys.note.created`` event is emitted. This makes event replay
  safe (durable EventBus at-least-once delivery, ADR-008).

Non-goals for this slice:

- No wikilink extraction (Slice 2.6 pipeline is a separate concern —
  the INSIGHT note body is short and typically has no wikilinks).
- No tag association (spec §2.12 lists ``tags=['apex-intention']`` in
  the prose but the handler stays lean: tag association is a follow-up
  once APEX confirms the payload shape).  The design is forward-
  compatible: adding a tag upsert is a 6-line change once agreed.

The handler is intentionally **fault-tolerant of malformed payloads**.
The kernel ``EventBus`` swallows handler exceptions per
:mod:`~rigpa.core.events.bus`, so a bad publisher would otherwise
silently drop the entire event stream. We log-and-return on shape
violations rather than raise, matching the ingestion path in
:mod:`rigpa_knowsys.services.ingest_service`.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import structlog
from sqlalchemy import select

from rigpa_knowsys.models import Note
from rigpa_knowsys.services.events import (
    APEX_INTENTION_UPDATED_TOPIC,
    NoteCreatedPayload,
    publish_note_created,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    AsyncSessionFactory = async_sessionmaker[AsyncSession]
    EventHandler = Callable[[str, Any], Awaitable[None]]


log = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Constants (spec §2.12)
# ---------------------------------------------------------------------------

#: The source_trigger that gates INSIGHT-note creation. APEX may emit
#: ``apex.intention.updated`` for other reasons (user edit, autonomous
#: recompute) — only the ``magi_reply`` variant closes the LMS loop.
MAGI_REPLY_TRIGGER: str = "magi_reply"

#: PARA folder for freshly created LMS-loop INSIGHT notes.
INBOX_FOLDER: str = "00-inbox"

#: Concrete ``notes.type`` value for LMS-loop-produced notes (lowercase
#: per the ``Note.type`` column doc: "'note', 'folder', 'insight',
#: 'flashcard'").
INSIGHT_NOTE_TYPE: str = "insight"


# ---------------------------------------------------------------------------
# Handler factory
# ---------------------------------------------------------------------------


def build_apex_intention_updated_handler(
    session_factory: AsyncSessionFactory,
) -> EventHandler:
    """Return an :class:`EventHandler` bound to ``session_factory``.

    The handler is a closure so we can defer session-factory acquisition
    to plugin startup (background tasks can't use the FastAPI
    ``get_session`` dependency — see
    :func:`rigpa.core.database.get_session_factory`).

    Args:
        session_factory: An ``async_sessionmaker`` yielding
            :class:`~sqlalchemy.ext.asyncio.AsyncSession` instances.

    Returns:
        An awaitable ``(event_type, payload) -> None`` callable suitable
        for :meth:`rigpa.core.events.EventBus.subscribe`.
    """

    async def _handle(event_type: str, payload: Any) -> None:  # noqa: ANN401
        if event_type != APEX_INTENTION_UPDATED_TOPIC:
            # Defensive: the bus dispatches by topic, so this branch is
            # dead code in normal operation. Keeping it makes the
            # handler safe to call directly from unit tests that pass a
            # different event_type by mistake.
            log.warning(
                "knowsys_lms_handler_wrong_topic",
                got=event_type,
                expected=APEX_INTENTION_UPDATED_TOPIC,
            )
            return

        if not isinstance(payload, dict):
            log.warning(
                "knowsys_lms_handler_bad_payload_type",
                payload_type=type(payload).__name__,
            )
            return

        source_trigger = payload.get("source_trigger")
        if source_trigger != MAGI_REPLY_TRIGGER:
            # Not our variant — silently drop. Other subscribers
            # (Gnosis, HealthLink) will handle their triggers.
            log.debug(
                "knowsys_lms_handler_skipped_trigger",
                source_trigger=source_trigger,
            )
            return

        intention_id = payload.get("intention_id")
        if not isinstance(intention_id, str) or not intention_id:
            log.warning(
                "knowsys_lms_handler_missing_intention_id",
                payload_keys=sorted(payload.keys()),
            )
            return

        # Optional descriptive fields. Missing values fall back to
        # deterministic strings so the note is still useful for a human
        # scanning the inbox, and so tests can assert on stable text.
        label = payload.get("label")
        if not isinstance(label, str) or not label:
            label = f"Intention {intention_id}"
        current_state = payload.get("current_state")
        if not isinstance(current_state, str):
            current_state = ""

        title = label
        body = (
            f"Intention update: {current_state}"
            if current_state
            else "Intention update: (no state provided)"
        )

        async with session_factory() as session:
            # Idempotency: dedup on external_ref. The Slice 2.11+ DB has
            # a partial index ``ix_notes_external_ref WHERE external_ref
            # IS NOT NULL`` so this lookup is O(log n).
            existing_stmt = select(Note.id).where(Note.external_ref == intention_id)
            existing_id = (await session.execute(existing_stmt)).scalar_one_or_none()
            if existing_id is not None:
                log.info(
                    "knowsys_lms_handler_dedup_hit",
                    intention_id=intention_id,
                    existing_note_id=str(existing_id),
                )
                return

            now = datetime.now(UTC)
            note = Note(
                id=uuid.uuid4(),
                title=title,
                body=body,
                type=INSIGHT_NOTE_TYPE,
                para_folder=INBOX_FOLDER,
                external_ref=intention_id,
                created_at=now,
                updated_at=now,
            )
            session.add(note)
            await session.commit()
            await session.refresh(note)

            log.info(
                "knowsys_lms_handler_note_created",
                intention_id=intention_id,
                note_id=str(note.id),
                para_folder=INBOX_FOLDER,
                note_type=INSIGHT_NOTE_TYPE,
            )

            await publish_note_created(
                NoteCreatedPayload(
                    note_id=note.id,
                    note_type=INSIGHT_NOTE_TYPE,
                    para_folder=INBOX_FOLDER,
                    source_topic=APEX_INTENTION_UPDATED_TOPIC,
                    external_ref=intention_id,
                )
            )

    # Give the closure a stable ``__qualname__`` so EventBus debug logs
    # (which read ``handler.__qualname__``) and later ``unsubscribe``
    # calls have a human-readable identity.
    _handle.__qualname__ = "handle_apex_intention_updated"
    return _handle


# ---------------------------------------------------------------------------
# Public factory used by KnowsysPlugin.get_event_handlers()
# ---------------------------------------------------------------------------


def build_event_handlers(
    session_factory: AsyncSessionFactory,
) -> dict[str, EventHandler]:
    """Return the ``event_type → handler`` mapping for Knowsys.

    Kept as a factory so :class:`~rigpa_knowsys.plugin.KnowsysPlugin`
    can materialise it once at startup with a bound
    ``session_factory``. Tests can call this directly with an in-memory
    ``async_sessionmaker`` to exercise the mapping shape.
    """
    return {
        APEX_INTENTION_UPDATED_TOPIC: build_apex_intention_updated_handler(
            session_factory
        ),
    }


__all__ = [
    "APEX_INTENTION_UPDATED_TOPIC",
    "INBOX_FOLDER",
    "INSIGHT_NOTE_TYPE",
    "MAGI_REPLY_TRIGGER",
    "build_apex_intention_updated_handler",
    "build_event_handlers",
]
