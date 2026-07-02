"""Subscriber for the ``constitution.amended`` topic (Slice 5.8).

Establishes the governance edge that lets the Magi plugin reload its cached
:class:`~rigpa_magi.policy.PolicySnapshot` when the constitution is amended.
On startup the plugin cold-loads the constitution version into the
:class:`~rigpa_magi.policy.PolicyCache`; this subscriber then reloads it on
each ``constitution.amended`` envelope so subsequent council requests are
evaluated against the current version.

Spec-vs-repo drift (repo reality wins): the phase spec's topic
``governance.constitution.amended`` does not exist on ``main``. The real topic
registered in ``BOOTSTRAP_SCHEMAS`` is ``constitution.amended`` with the
:class:`~rigpa.protocols.events.constitution.v1.ConstitutionAmendedPayload`
(``to_version`` int).

The handler is defensive (mirroring the Slice 5.6/5.7 subscribers): it accepts
either a mapping (the JSON payload the bus carries after ``model_dump``) or a
bare attribute-object, and a malformed/absent payload logs a warning and
returns early rather than raising (the legacy bus swallows handler exceptions,
but a clean early-return keeps the signal visible in tests).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import structlog
from rigpa.core.events import get_event_bus

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from rigpa_magi.policy import PolicyCache

log = structlog.get_logger(__name__)
_stdlog = logging.getLogger(__name__)

__all__ = [
    "CONSTITUTION_AMENDED_TOPIC",
    "handle_constitution_amended",
    "subscribe_constitution",
    "unsubscribe_constitution",
]


#: Local mirror of the kernel constant. Duplicated intentionally per ADR-007
#: (no cross-plugin imports of the governance event string); if the topic
#: string drifts, the two constants disagree and the test-suite catches it.
CONSTITUTION_AMENDED_TOPIC: str = "constitution.amended"


def _get(payload: Any, key: str) -> Any:
    """Read ``key`` from a mapping payload or an attribute-object payload."""
    if isinstance(payload, dict):
        return payload.get(key)
    return getattr(payload, key, None)


async def handle_constitution_amended(event_type: str, payload: Any, *, cache: PolicyCache) -> None:
    """Reload the policy cache from one ``constitution.amended`` envelope.

    Extracts ``to_version`` (dict OR attribute-object) and triggers an atomic
    :meth:`~rigpa_magi.policy.PolicyCache.reload`. A malformed payload (no
    integer ``to_version``) logs a warning and returns early — it never raises
    and never reloads.
    """
    del event_type  # already known via the subscription; kept for API parity
    to_version = _get(payload, "to_version")
    if not isinstance(to_version, int) or isinstance(to_version, bool):
        _stdlog.warning("magi_constitution_amended_missing_to_version: payload=%r", payload)
        return
    await cache.reload(expected_version=to_version)
    log.info("magi_constitution_amended_reloaded", to_version=to_version)


def subscribe_constitution(cache: PolicyCache) -> Callable[[str, Any], Awaitable[None]]:
    """Register a closure handler on the shared EventBus.

    Builds a handler that closes over ``cache`` and subscribes it to
    :data:`CONSTITUTION_AMENDED_TOPIC`. Returns the exact handler reference so
    :func:`unsubscribe_constitution` can remove the same object during
    shutdown. Called from :py:meth:`MagiPlugin.startup`.
    """

    async def _handler(event_type: str, payload: Any) -> None:
        await handle_constitution_amended(event_type, payload, cache=cache)

    get_event_bus().subscribe(CONSTITUTION_AMENDED_TOPIC, _handler)
    log.debug("magi_subscribed_constitution", topic=CONSTITUTION_AMENDED_TOPIC)
    return _handler


def unsubscribe_constitution(handler: Callable[[str, Any], Awaitable[None]]) -> None:
    """Remove the exact handler ref returned by :func:`subscribe_constitution`.

    Symmetric with subscribe (closure identity — the same object must be passed
    back). Idempotent — the bus silently ignores an already-removed handler.
    """
    get_event_bus().unsubscribe(CONSTITUTION_AMENDED_TOPIC, handler)
