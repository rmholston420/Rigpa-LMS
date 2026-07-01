"""Subscriber for the ``knowsys.note.created`` topic (Slice 4.4).

Establishes the event edge described in ``phase-04-reconciliation.md``
D19 and ``phase-04-gnosis-plugin.md`` §4.D acceptance criterion #3.

Slice 4.4 responsibilities:

* Register a handler on the shared in-process EventBus so
  ``knowsys.note.created`` envelopes are delivered to Gnosis.
* Log receipt with structured fields so integration tests can assert
  the handler ran.
* Record a stub trace of what the full flow will do (fetch note body
  via the Knowsys MCP ``get_note`` endpoint, embed it, upsert into the
  Gnosis-owned Qdrant collection).

Slice 4.4 does **not** perform the embed-and-upsert. The payload only
carries ``note_id / note_type / para_folder / source_topic /
external_ref`` — the note body is not part of the event by design
(payload size cap). ADR-007 forbids direct cross-plugin imports
(``from rigpa_knowsys...``), so the real fetch requires the Knowsys
MCP endpoint plus an MCP token minted through the governance service.
Both land in Phase 1 (MCP core) + Slice 4.M (governance token issuer).

The handler is defensive: it accepts either a mapping (JSON payload
from the bus after ``asdict``) or a bare
:class:`~rigpa_knowsys.services.events.NoteCreatedPayload`-shaped
object — tests can push either form.
"""

from __future__ import annotations

import logging
from typing import Any

import structlog

from rigpa.core.events import get_event_bus

log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)

__all__ = [
    "NOTE_CREATED_TOPIC",
    "handle_note_created",
    "subscribe_note_created",
]


#: Local mirror of the Knowsys constant. Duplicated intentionally per
#: ADR-007 (no cross-plugin imports); if the topic string drifts the
#: two constants will disagree and the test-suite will catch it.
NOTE_CREATED_TOPIC: str = "knowsys.note.created"


async def handle_note_created(event_type: str, payload: Any) -> None:
    """Handle one ``knowsys.note.created`` envelope.

    Matches the kernel ``EventHandler`` signature
    ``(event_type, payload) -> Awaitable[None]``. Accepts the raw
    payload dict published by
    :func:`rigpa_knowsys.services.events.publish_note_created`.
    Slice 4.4 only logs receipt; a Slice-4.5+ follow-up wires the
    embed-and-upsert flow once the Knowsys MCP endpoint exists.

    The handler intentionally swallows keying errors so a malformed
    payload does not crash the bus (``EventBus.publish`` already
    swallows handler exceptions, but structured logging keeps the
    signal visible in tests).
    """
    del event_type  # already known via the subscription; kept for API parity
    if isinstance(payload, dict):
        note_id = payload.get("note_id")
        note_type = payload.get("note_type")
        para_folder = payload.get("para_folder")
        source_topic = payload.get("source_topic")
        external_ref = payload.get("external_ref")
    else:
        # Bare dataclass or pydantic model shape.
        note_id = getattr(payload, "note_id", None)
        note_type = getattr(payload, "note_type", None)
        para_folder = getattr(payload, "para_folder", None)
        source_topic = getattr(payload, "source_topic", None)
        external_ref = getattr(payload, "external_ref", None)

    if note_id is None:
        _stdlog.warning("gnosis_note_created_missing_note_id: payload=%r", payload)
        return

    log.info(
        "gnosis_note_created_received",
        note_id=str(note_id),
        note_type=note_type,
        para_folder=para_folder,
        source_topic=source_topic,
        external_ref=external_ref,
        # TODO(slice-4.5): fetch note body via Knowsys MCP get_note,
        # embed via LocalEmbeddingService, upsert into the
        # gnosis_memory Qdrant collection.
        deferred_action="embed_and_upsert",
    )
    # Mirror to the stdlib logger so pytest's ``caplog`` fixture (which
    # does not intercept structlog's default stdout renderer) can
    # assert on receipt without needing a structlog processor rig.
    _stdlog.info(
        "gnosis_note_created_received note_id=%s note_type=%s para_folder=%s "
        "source_topic=%s external_ref=%s deferred_action=embed_and_upsert",
        note_id,
        note_type,
        para_folder,
        source_topic,
        external_ref,
    )


def subscribe_note_created() -> None:
    """Register :func:`handle_note_created` on the shared EventBus.

    Idempotent — the in-process ``EventBus`` allows repeated
    ``subscribe`` calls but they only wire once per (topic, handler)
    pair. Called from :py:meth:`GnosisPlugin.startup` at Slice 4.4.
    """
    bus = get_event_bus()
    bus.subscribe(NOTE_CREATED_TOPIC, handle_note_created)
    log.debug(
        "gnosis_subscribed_note_created",
        topic=NOTE_CREATED_TOPIC,
        handler="handle_note_created",
    )
