"""rigpa_gnosis — embedding-service plugin for Rigpa-LMS.

Slice 4.2 ships the concrete :class:`LocalEmbeddingService` behind the
frozen ``EmbeddingService`` Protocol seam (PR #11, ADR-036). The
service still uses a deterministic hash backend — the live fastembed +
``colbert-ai`` weights land in Slice 4.3, gated by
``RIGPA_PLUGIN_GNOSIS_PHASE_4_LIVE_MODEL=1``.
"""

from __future__ import annotations

from rigpa_gnosis.plugin import GnosisPlugin
from rigpa_gnosis.services import get_embedding_service
from rigpa_gnosis.services.local_embedding import LocalEmbeddingService

__all__ = ["GnosisPlugin", "LocalEmbeddingService", "get_embedding_service"]
__version__ = "0.1.0"
