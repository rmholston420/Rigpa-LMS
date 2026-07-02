"""Subscribers for the Gnosis research topics (Slice 5.7).

Establishes the event edge that lets the Magi council cache recent Gnosis
research so it can attach the most relevant reports to an incoming
:class:`~rigpa_magi.schemas.CouncilRequest` before fan-out.

Spec-vs-repo drift (repo reality wins): the phase spec's single
``gnosis.report.completed`` event does not exist on ``main``. Per decision D1
the cache instead subscribes to BOTH ends of a real research thread —
``gnosis.research.started`` (which carries the ``raw_query`` used for keyword
matching) seeds an entry, and ``gnosis.research.stage_complete`` marks that
thread ready. Only ready entries are eligible for attachment. See
:mod:`rigpa_magi.evidence` for the cache and matcher.

Both handlers are defensive (mirroring the Slice 5.6 meditation subscriber
and the Gnosis→Knowsys subscriber): they accept either a mapping (the JSON
payload the bus carries after ``model_dump``) or a bare attribute-object, and
a payload missing its required key logs a warning and returns early rather
than raising (the legacy bus swallows handler exceptions, but a clean
early-return keeps the signal visible in tests). Field names are duck-typed
locally rather than imported, matching the house subscriber convention (no
kernel-protocol import in the hot path); the real payload schemas are used
only in the test/dev mock helper.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import structlog
from rigpa.core.events import get_event_bus

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from rigpa_magi.evidence import EvidenceCache

log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)

__all__ = [
    "RESEARCH_STAGE_COMPLETE_TOPIC",
    "RESEARCH_STARTED_TOPIC",
    "subscribe_gnosis_evidence",
    "unsubscribe_gnosis_evidence",
]


#: Local mirrors of the kernel Gnosis constants. Duplicated intentionally per
#: ADR-007 (no cross-plugin imports of the Gnosis event strings); if a topic
#: string drifts, the two constants disagree and the test-suite catches it.
RESEARCH_STARTED_TOPIC: str = "gnosis.research.started"
RESEARCH_STAGE_COMPLETE_TOPIC: str = "gnosis.research.stage_complete"


def _get(payload: Any, key: str) -> Any:
    """Read ``key`` from a mapping payload or an attribute-object payload."""
    if isinstance(payload, dict):
        return payload.get(key)
    return getattr(payload, key, None)


async def handle_research_started(event_type: str, payload: Any, cache: EvidenceCache) -> None:
    """Seed the cache from one ``gnosis.research.started`` envelope.

    Extracts ``thread_id`` / ``raw_query`` (dict OR attribute-object) and
    seeds an entry. A payload missing either required field logs a warning and
    returns early (never raises).
    """
    del event_type  # already known via the subscription; kept for API parity
    thread_id = _get(payload, "thread_id")
    raw_query = _get(payload, "raw_query")
    if not thread_id or not raw_query:
        _stdlog.warning("magi_gnosis_research_started_missing_fields: payload=%r", payload)
        return

    user_id = _get(payload, "user_id") or ""
    await cache.seed(str(thread_id), str(raw_query), user_id=str(user_id))
    log.info("magi_gnosis_research_started_cached", thread_id=str(thread_id))


async def handle_research_stage_complete(
    event_type: str, payload: Any, cache: EvidenceCache
) -> None:
    """Mark a cached thread ready from one ``gnosis.research.stage_complete``.

    Extracts ``thread_id`` (dict OR attribute-object) and flips the seeded
    entry to eligible, storing ``result_count`` / ``scope_hash`` for the
    attachment summary. A missing ``thread_id`` logs a warning and returns
    early (never raises).
    """
    del event_type  # already known via the subscription; kept for API parity
    thread_id = _get(payload, "thread_id")
    if not thread_id:
        _stdlog.warning("magi_gnosis_stage_complete_missing_thread_id: payload=%r", payload)
        return

    result_count = _get(payload, "result_count")
    scope_hash = _get(payload, "scope_hash")
    await cache.mark_ready(
        str(thread_id),
        result_count=result_count,
        scope_hash=str(scope_hash) if scope_hash is not None else None,
    )
    log.info("magi_gnosis_stage_complete_ready", thread_id=str(thread_id))


def subscribe_gnosis_evidence(
    cache: EvidenceCache,
) -> tuple[Callable[[str, Any], Awaitable[None]], Callable[[str, Any], Awaitable[None]]]:
    """Register both Gnosis handlers on the shared EventBus.

    Builds two closures that bind ``cache`` and subscribes them to
    :data:`RESEARCH_STARTED_TOPIC` and :data:`RESEARCH_STAGE_COMPLETE_TOPIC`.
    Returns the exact handler references (started, stage_complete) so
    :func:`unsubscribe_gnosis_evidence` can remove the same objects during
    shutdown. Called from :py:meth:`MagiPlugin.startup`.
    """

    async def _on_started(event_type: str, payload: Any) -> None:
        await handle_research_started(event_type, payload, cache)

    async def _on_stage_complete(event_type: str, payload: Any) -> None:
        await handle_research_stage_complete(event_type, payload, cache)

    bus = get_event_bus()
    bus.subscribe(RESEARCH_STARTED_TOPIC, _on_started)
    bus.subscribe(RESEARCH_STAGE_COMPLETE_TOPIC, _on_stage_complete)
    log.debug(
        "magi_subscribed_gnosis_evidence",
        started_topic=RESEARCH_STARTED_TOPIC,
        stage_complete_topic=RESEARCH_STAGE_COMPLETE_TOPIC,
    )
    return _on_started, _on_stage_complete


def unsubscribe_gnosis_evidence(
    handlers: tuple[Callable[[str, Any], Awaitable[None]], Callable[[str, Any], Awaitable[None]]],
) -> None:
    """Remove the exact handler refs returned by :func:`subscribe_gnosis_evidence`.

    Symmetric with subscribe: the same ``(started, stage_complete)`` tuple must
    be passed back so both closures are unwired. Idempotent — the bus silently
    ignores an already-removed handler.
    """
    started, stage_complete = handlers
    bus = get_event_bus()
    bus.unsubscribe(RESEARCH_STARTED_TOPIC, started)
    bus.unsubscribe(RESEARCH_STAGE_COMPLETE_TOPIC, stage_complete)
