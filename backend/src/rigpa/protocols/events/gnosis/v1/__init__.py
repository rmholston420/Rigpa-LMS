"""Gnosis domain event schemas — v1 (Phase 4).

Slice 4.3 introduces :class:`StageCompletePayload` for
``gnosis.research.stage_complete``. Slice 4.6 adds
:class:`ConfidenceDeltaPayload` for ``gnosis.confidence.delta`` (the
VALIDATE 5%-gate signal). Slice 4.9 adds :class:`ResearchStartedPayload`
for ``gnosis.research.started`` and :class:`EmbeddingReadyPayload` for
``gnosis.embedding.ready``.
"""

from __future__ import annotations

from rigpa.protocols.events.gnosis.v1.confidence_delta import ConfidenceDeltaPayload
from rigpa.protocols.events.gnosis.v1.embedding_ready import EmbeddingReadyPayload
from rigpa.protocols.events.gnosis.v1.research_started import (
    ResearchStartedPayload,
)
from rigpa.protocols.events.gnosis.v1.stage_complete import StageCompletePayload

__all__ = [
    "ConfidenceDeltaPayload",
    "EmbeddingReadyPayload",
    "ResearchStartedPayload",
    "StageCompletePayload",
]
