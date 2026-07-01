"""Gnosis service layer.

Slice 4.2 ships :class:`LocalEmbeddingService` — a structural
implementation of the ``EmbeddingService`` Protocol frozen in PR #11
(``plugins/knowsys/src/rigpa_knowsys/services/embedding_protocol.py``).
"""

from __future__ import annotations

from rigpa_gnosis.services.local_embedding import (
    LocalEmbeddingService,
    get_embedding_service,
)

__all__ = ["LocalEmbeddingService", "get_embedding_service"]
