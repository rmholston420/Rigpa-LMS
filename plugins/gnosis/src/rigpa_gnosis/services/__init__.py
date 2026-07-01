"""Gnosis service layer.

Slice 4.2 shipped :class:`LocalEmbeddingService` — a deterministic
hash-based backend that structurally satisfies the ``EmbeddingService``
Protocol frozen in PR #11
(``plugins/knowsys/src/rigpa_knowsys/services/embedding_protocol.py``,
ADR-036).

Slice 4.2.1 adds :class:`LiveEmbeddingService` — a real fastembed +
ColBERT-v2 backend that also satisfies the Protocol. It is only
constructed when the ``PHASE_4_LIVE_MODEL`` gate is on. The selector
:func:`get_embedding_service` is the single choice point; plugin code
never imports the two service classes directly.

See ``plugins/gnosis/README.md`` for activation instructions.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rigpa_gnosis.services.local_embedding import (
    COLBERT_TOKEN_DIM,
    DEFAULT_COLBERT_MODEL,
    DEFAULT_DENSE_MODEL,
    DENSE_EMBEDDING_DIM,
    LocalEmbeddingService,
)

if TYPE_CHECKING:
    # Imported for type hints only; the runtime import lives inside
    # ``get_embedding_service`` so a base install (no ``live`` extra)
    # never triggers a ``fastembed`` / ``colbert-ai`` import chain.
    from rigpa_gnosis.services.live_embedding import LiveEmbeddingService


def get_embedding_service(
    *,
    live_model_enabled: bool = False,
) -> "LocalEmbeddingService | LiveEmbeddingService":
    """Return an ``EmbeddingService`` implementation.

    Parameters
    ----------
    live_model_enabled:
        When ``False`` (default) returns a fresh :class:`LocalEmbeddingService`
        — deterministic hash backend, zero ML dependencies, cheap to
        construct, safe in sandbox / CI.

        When ``True`` returns a fresh :class:`LiveEmbeddingService` — real
        fastembed + ColBERT-v2 backend. The heavy ML imports happen only
        when the returned instance is called (``embed`` / ``embed_tokens``),
        never at selector time. Callers must ensure the ``live`` extra
        (``uv sync --project . --extra live`` or the equivalent group) is
        installed before invoking ``embed`` / ``embed_tokens``, otherwise
        the first call raises ``ModuleNotFoundError``.

    The plugin's ``startup`` passes
    ``live_model_enabled=self._settings.phase_4_live_model``. Tests may
    call this factory directly.
    """
    if live_model_enabled:
        # Local import — see module docstring. Base install has no
        # ``live_embedding`` runtime deps but the module itself imports
        # ``fastembed`` / ``colbert-ai`` lazily inside method bodies,
        # so importing the class alone is safe.
        from rigpa_gnosis.services.live_embedding import LiveEmbeddingService

        return LiveEmbeddingService()
    return LocalEmbeddingService(live_model_enabled=False)


__all__ = [
    "COLBERT_TOKEN_DIM",
    "DEFAULT_COLBERT_MODEL",
    "DEFAULT_DENSE_MODEL",
    "DENSE_EMBEDDING_DIM",
    "LocalEmbeddingService",
    "get_embedding_service",
]
