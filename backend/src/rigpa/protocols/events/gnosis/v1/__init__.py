"""Gnosis domain event schemas — v1 (Phase 4).

Slice 4.3 introduces :class:`StageCompletePayload` for
``gnosis.research.stage_complete``. Slice 4.6 adds
:class:`ConfidenceDeltaPayload` for ``gnosis.confidence.delta`` (the
VALIDATE 5%-gate signal). Later slices in Phase 4 add per-stage
envelope schemas as they land.
"""

from __future__ import annotations

from rigpa.protocols.events.gnosis.v1.confidence_delta import ConfidenceDeltaPayload
from rigpa.protocols.events.gnosis.v1.stage_complete import StageCompletePayload

__all__ = ["ConfidenceDeltaPayload", "StageCompletePayload"]
