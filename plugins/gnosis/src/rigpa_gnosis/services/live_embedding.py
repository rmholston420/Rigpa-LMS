"""``LiveEmbeddingService`` — real fastembed + ColBERT-v2 backend.

Structurally satisfies the ``EmbeddingService`` Protocol (frozen in
``plugins/knowsys/src/rigpa_knowsys/services/embedding_protocol.py``,
ADR-036). Uses local machine-learning model weights: dense embeddings
via ``fastembed`` (BAAI/bge-base-en-v1.5, 768-dim) and token-level
embeddings via ``colbert-ai`` (ColBERT-v2, 128-dim per token).

Activation contract
-------------------

This backend is **only** constructed when both of:

1. The process env var ``PHASE_4_LIVE_MODEL=1`` is set at kernel
   bootstrap (Slice 4.2 gate flag).
2. ``GnosisSettings.phase_4_live_model`` is truthy (defaults to
   ``False``; can be overridden per-deploy via
   ``RIGPA_PLUGIN_GNOSIS_PHASE_4_LIVE_MODEL=1``).

The selector in :mod:`rigpa_gnosis.services` (``get_embedding_service``)
enforces this — plugin code never imports this module directly.

Why lazy imports
----------------

``fastembed`` and ``colbert-ai`` are declared under the ``live`` extra
in ``pyproject.toml`` — they are **not** installed in the base or dev
environments (which run every day in CI on Colossus and in the
sandbox). Importing them at module load would break the sandbox venv
with ``ModuleNotFoundError`` even when the live path is never taken.

So the two heavy imports live inside the private ``_load_*`` helpers,
which are called from ``embed`` / ``embed_tokens`` on **first use**.
Construction of :class:`LiveEmbeddingService` is cheap — no model
weights are downloaded until the first call.

Cross-references
----------------

- Integration Plan §19.4 pins ``BAAI/bge-base-en-v1.5`` (768-dim) as
  the dense embedder and ColBERT-v2 (128-dim) as the late-interaction
  reranker. This module's default model identifiers match those pins.
- Integration Plan §20.1 / ADR-036 mandates ``gnosis`` as the *single
  embedding authority*. Knowsys consumes this service via the frozen
  Protocol; no local ML backend is allowed inside Knowsys.
- The tripwire test ``test_constants_match_protocol`` (Slice 4.2) also
  guards the constants used here — they're imported from
  ``local_embedding`` to keep drift impossible.
"""

from __future__ import annotations

from typing import Any

import structlog

from rigpa_gnosis.services.local_embedding import (
    COLBERT_TOKEN_DIM,
    DEFAULT_COLBERT_MODEL,
    DEFAULT_DENSE_MODEL,
    DENSE_EMBEDDING_DIM,
)

log = structlog.get_logger(__name__)


class LiveEmbeddingService:
    """Real fastembed + ColBERT-v2 backend (activated by ``PHASE_4_LIVE_MODEL``).

    Structurally satisfies the ``EmbeddingService`` Protocol. Instances are
    cheap to construct — actual model weights are loaded on first ``embed``
    / ``embed_tokens`` call.

    Parameters
    ----------
    dense_model_id:
        fastembed model identifier for dense sentence embeddings. Defaults
        to :data:`DEFAULT_DENSE_MODEL` (``bge-base-en-v1.5``). Override
        via constructor argument or by setting
        ``RIGPA_PLUGIN_GNOSIS_DENSE_MODEL`` and letting
        :class:`GnosisSettings` propagate it.
    colbert_model_id:
        colbert-ai checkpoint identifier for token embeddings. Defaults
        to :data:`DEFAULT_COLBERT_MODEL` (``colbert-v2``).
    """

    def __init__(
        self,
        *,
        dense_model_id: str | None = None,
        colbert_model_id: str | None = None,
    ) -> None:
        self.dense_model_id = dense_model_id or DEFAULT_DENSE_MODEL
        self.colbert_model_id = colbert_model_id or DEFAULT_COLBERT_MODEL
        self.live_model_enabled = True
        # Lazy-loaded on first call. ``Any`` because we don't want to
        # depend on fastembed/colbert-ai types at import time.
        self._dense_model: Any | None = None
        self._colbert_model: Any | None = None
        log.info(
            "gnosis.live_embedding.constructed",
            dense_model=self.dense_model_id,
            colbert_model=self.colbert_model_id,
        )

    # -----------------------------------------------------------------
    # Lazy model loaders
    # -----------------------------------------------------------------

    def _load_dense_model(self) -> Any:
        """Return a cached fastembed ``TextEmbedding`` instance.

        Import is deliberately local — ``fastembed`` lives under the
        ``live`` extra and is missing from base installs.
        """
        if self._dense_model is None:
            log.info(
                "gnosis.live_embedding.dense_load_start",
                model=self.dense_model_id,
            )
            from fastembed import TextEmbedding  # local import (see module docstring)

            self._dense_model = TextEmbedding(model_name=self.dense_model_id)
            log.info(
                "gnosis.live_embedding.dense_load_complete",
                model=self.dense_model_id,
            )
        return self._dense_model

    def _load_colbert_model(self) -> Any:
        """Return a cached ColBERT-v2 checkpoint. Local import for the same reason as dense."""
        if self._colbert_model is None:
            log.info(
                "gnosis.live_embedding.colbert_load_start",
                model=self.colbert_model_id,
            )
            # Local import — colbert-ai lives under the ``live`` extra.
            from colbert.modeling.checkpoint import Checkpoint
            from colbert.infra import ColBERTConfig

            config = ColBERTConfig(doc_maxlen=180, query_maxlen=32)
            self._colbert_model = Checkpoint(self.colbert_model_id, colbert_config=config)
            log.info(
                "gnosis.live_embedding.colbert_load_complete",
                model=self.colbert_model_id,
            )
        return self._colbert_model

    # -----------------------------------------------------------------
    # EmbeddingService protocol surface
    # -----------------------------------------------------------------

    async def embed(
        self,
        text: str,
        *,
        model: str = DEFAULT_DENSE_MODEL,
        workload_hint: str = "query",
    ) -> list[float]:
        """Return a dense embedding vector for ``text``.

        Vector length equals :data:`DENSE_EMBEDDING_DIM` (768). The
        ``model`` argument is accepted for Protocol conformance; if it
        differs from ``self.dense_model_id`` the current implementation
        logs a warning and uses the constructor-configured model. Full
        multi-model support is a Slice 4.4+ concern.
        """
        del workload_hint  # accepted for Protocol conformance
        if model != self.dense_model_id:
            log.warning(
                "gnosis.live_embedding.model_override_ignored",
                requested=model,
                configured=self.dense_model_id,
            )
        dense = self._load_dense_model()
        # fastembed's ``embed`` returns a generator of numpy arrays.
        vectors = list(dense.embed([text]))
        if not vectors:
            raise RuntimeError("fastembed returned no vector for input text")
        vec = vectors[0].tolist()
        if len(vec) != DENSE_EMBEDDING_DIM:
            raise RuntimeError(
                f"dense vector dim mismatch: got {len(vec)}, expected {DENSE_EMBEDDING_DIM}"
            )
        return vec

    async def embed_tokens(
        self,
        text: str,
        *,
        model: str = DEFAULT_COLBERT_MODEL,
        workload_hint: str = "query",
    ) -> list[list[float]]:
        """Return per-token ColBERT-v2 embeddings for ``text``.

        Each inner list has length :data:`COLBERT_TOKEN_DIM` (128).
        Empty input returns an empty outer list.
        """
        del workload_hint  # accepted for Protocol conformance
        if model != self.colbert_model_id:
            log.warning(
                "gnosis.live_embedding.colbert_override_ignored",
                requested=model,
                configured=self.colbert_model_id,
            )
        if not text.strip():
            return []
        colbert = self._load_colbert_model()
        # ColBERT's ``docFromText`` returns a torch tensor of shape (tokens, 128).
        tensors, _mask = colbert.docFromText([text], keep_dims="return_mask")
        # Take the first (only) document; convert to python list-of-list-of-float.
        rows = tensors[0].tolist()
        # Sanity check dimension.
        for row in rows:
            if len(row) != COLBERT_TOKEN_DIM:
                raise RuntimeError(
                    f"colbert token dim mismatch: got {len(row)}, expected {COLBERT_TOKEN_DIM}"
                )
        return rows

    def describe(self) -> dict[str, object]:
        """Diagnostic snapshot used by ``GnosisPlugin.health_check``."""
        return {
            "backend": "live",
            "live_model_enabled": self.live_model_enabled,
            "dense_dim": DENSE_EMBEDDING_DIM,
            "colbert_dim": COLBERT_TOKEN_DIM,
            "dense_model": self.dense_model_id,
            "colbert_model": self.colbert_model_id,
            "dense_loaded": self._dense_model is not None,
            "colbert_loaded": self._colbert_model is not None,
        }
