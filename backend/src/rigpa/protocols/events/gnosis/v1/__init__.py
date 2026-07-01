"""Gnosis domain event schemas — v1 (Phase 4).

Slice 4.3 introduces :class:`StageCompletePayload` for
``gnosis.research.stage_complete``. Later slices in Phase 4 add
per-stage envelope schemas as they land.
"""

from __future__ import annotations

from rigpa.protocols.events.gnosis.v1.stage_complete import StageCompletePayload

__all__ = ["StageCompletePayload"]
