"""rigpa.core.moltbook — Six-channel Moltbook scaffold (ADR-028).

The Moltbook is the kernel's shared multi-agent communication surface. Six
distinct channels carry traffic with different trust and review semantics. In
Phase 1 this module ships the channel enum, the Pydantic message contract,
and a minimal :class:`MoltbookClient` that publishes to / reads from a
:class:`~rigpa.core.events.valkey.StreamClient`. Domain wiring lands in later
phases.

Public surface
──────────────
``MoltbookChannel``         Enum of the six channel stream names.
``SPECULATIVE_ONLY``        Frozenset of channels whose payloads must never
                            be auto-promoted to production decisions.
``MoltbookMessage``         Pydantic v2 model carrying envelope + payload.
``MoltbookClient``          Async client wrapping a :class:`StreamClient`.
"""

from __future__ import annotations

from rigpa.core.moltbook.channels import SPECULATIVE_ONLY, MoltbookChannel
from rigpa.core.moltbook.client import MoltbookClient, MoltbookMessage

__all__ = [
    "SPECULATIVE_ONLY",
    "MoltbookChannel",
    "MoltbookClient",
    "MoltbookMessage",
]
