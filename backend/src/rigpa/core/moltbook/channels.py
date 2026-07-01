"""Moltbook channel enum (ADR-028).

The six Moltbook channels carry distinct traffic with different trust
semantics. ``DREAM`` is the only channel that is *speculative-only*: its
payloads must never be auto-promoted to production decisions without an
explicit human or governance gate.
"""

from __future__ import annotations

from enum import Enum


class MoltbookChannel(str, Enum):
    """Six Moltbook communication channels (ADR-028).

    Enum values are the canonical Valkey Stream key names — code should
    pass ``channel.value`` to the underlying client.
    """

    GOSSIP = "moltbook:gossip"
    """Low-confidence agent chatter, observation noise, hunches."""

    DEBATE = "moltbook:debate"
    """Multi-agent argumentation traffic. Structured pro/con turns."""

    PROPOSAL = "moltbook:proposal"
    """Formal change requests; consumed by governance + Forge planners."""

    OBSERVATION = "moltbook:observation"
    """Sensor + probe data: BioLink, telemetry, instrument readings."""

    SIGNAL = "moltbook:signal"
    """System-health + Algedonic alerts (kernel-internal control plane)."""

    DREAM = "moltbook:dream"
    """Speculative-only synthesis; NEVER auto-promoted (ADR-028 §3)."""


SPECULATIVE_ONLY: frozenset[MoltbookChannel] = frozenset({MoltbookChannel.DREAM})
"""Channels whose payloads must never be auto-promoted to production state."""


__all__ = ["SPECULATIVE_ONLY", "MoltbookChannel"]
