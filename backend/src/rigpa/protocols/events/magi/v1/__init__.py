"""Magi domain event schemas — v1 (Phase 5).

Slice 5.2 introduces the four council data contracts:
:class:`CouncilStartedPayload` for ``magi.council.started``,
:class:`MemberRepliedPayload` for ``magi.member.replied``,
:class:`CouncilResolvedPayload` for ``magi.council.resolved`` and
:class:`MessageSentPayload` for ``magi.message.sent``.

The ``register_magi`` helper + ``publish_*`` shims and the emit sites are
DEFERRED to Slice 5.5 (per the reconciliation D-series). This slice is a
pure contract freeze — importing these payloads has no side effects.
"""

from __future__ import annotations

from rigpa.protocols.events.magi.v1.council_resolved import CouncilResolvedPayload
from rigpa.protocols.events.magi.v1.council_started import CouncilStartedPayload
from rigpa.protocols.events.magi.v1.member_replied import MemberRepliedPayload
from rigpa.protocols.events.magi.v1.message_sent import MessageSentPayload

__all__ = [
    "CouncilResolvedPayload",
    "CouncilStartedPayload",
    "MemberRepliedPayload",
    "MessageSentPayload",
]
