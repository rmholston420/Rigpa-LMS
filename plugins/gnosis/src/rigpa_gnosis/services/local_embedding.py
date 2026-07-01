"""``LocalEmbeddingService`` — Gnosis's concrete embedding authority.

Structurally satisfies the ``EmbeddingService`` Protocol frozen in PR #11
(``plugins/knowsys/src/rigpa_knowsys/services/embedding_protocol.py``,
ADR-036). Two async methods:

- :py:meth:`embed` — dense sentence embeddings (768-dim ``bge-base-en-v1.5``).
- :py:meth:`embed_tokens` — token-level embeddings (128-dim ``colbert-v2``).

Slice 4.2 ships a **deterministic hash backend** that mirrors the
:class:`~tests.mocks.hash_embedding_service.HashEmbeddingService` used
in this plugin's own test suite. The backend is intentionally free of
any ML dependency (``fastembed``, ``sentence_transformers``,
``colbert-ai``, ``torch``, ``onnxruntime``, …) so:

- CI installs stay small and offline.
- The Slice 4.1 ``test_no_cross_plugin_imports`` invariant holds:
  Gnosis's runtime surface pulls in no external model client.
- Knowsys can be wired to a real ``EmbeddingService`` end-to-end
  today (Slices 4.5–4.6) without needing torch on the box.

The ``PHASE_4_LIVE_MODEL`` gate is accepted here but does **not**
activate live model weights yet. When set the service logs a warning
and continues to serve deterministic vectors. The live fastembed +
ColBERT backend lands in Slice 4.3 (see
``docs/Rigpa-LMS-Integration-Plan.md`` Phase 4 §4.3).

Structural conformance is asserted by
:py:func:`tests.test_local_embedding_service.test_service_satisfies_embedding_protocol`
via ``isinstance(instance, EmbeddingService)`` — no runtime import of
``rigpa_knowsys`` is required from Gnosis's runtime modules
(``@runtime_checkable`` Protocols compare shape, not identity).
"""

from __future__ import annotations

import hashlib
import math
from typing import Any, Literal

import structlog

log = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Local copies of the Protocol constants. Duplicating the four scalars
# here (instead of importing from ``rigpa_knowsys``) keeps Gnosis's
# runtime surface free of any cross-plugin dependency (ADR-007).
# The values MUST stay in lock-step with the frozen Protocol module —
# see ``tests/test_local_embedding_service.py::test_constants_match_protocol``.
# ---------------------------------------------------------------------------

#: Dense sentence-embedding dimension (bge-base-en-v1.5).
DENSE_EMBEDDING_DIM: int = 768

#: ColBERT-v2 token-embedding dimension.
COLBERT_TOKEN_DIM: int = 128

#: Default dense model identifier.
DEFAULT_DENSE_MODEL: str = "bge-base-en-v1.5"

#: Default ColBERT model identifier.
DEFAULT_COLBERT_MODEL: str = "colbert-v2"

#: Accepted ``workload_hint`` values. Mirrors the Protocol's ``Literal``.
WorkloadHint = Literal["query", "indexing", "embedding"]


# ---------------------------------------------------------------------------
# Deterministic hash helpers
# ---------------------------------------------------------------------------


def _tokens(text: str) -> list[str]:
    """Naive whitespace + lower tokenisation. Good enough for the hash backend."""
    return [tok for tok in text.lower().split() if tok]


def _hash_bytes(seed: str, salt: str, length: int) -> bytes:
    """Return ``length`` deterministic bytes for the ``(seed, salt)`` pair.

    ``blake2b`` with a 64-byte digest is the fastest stdlib option; we
    chain digests with a monotonic counter to reach arbitrary lengths.
    """
    buf = bytearray()
    counter = 0
    while len(buf) < length:
        h = hashlib.blake2b(
            f"{seed}|{salt}|{counter}".encode(),
            digest_size=64,
        )
        buf.extend(h.digest())
        counter += 1
    return bytes(buf[:length])


def _bytes_to_unit_vector(raw: bytes) -> list[float]:
    """Map ``raw`` bytes to a unit-norm float vector.

    Each byte is interpreted as a signed offset in ``[-0.5, 0.5)``, then
    the whole vector is L2-normalised so downstream cosine similarity
    and ColBERT MAX_SIM see the same numeric range as a real model.
    """
    values = [(b / 255.0) - 0.5 for b in raw]
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0.0:
        return values
    return [v / norm for v in values]


# ---------------------------------------------------------------------------
# Concrete service
# ---------------------------------------------------------------------------


class LocalEmbeddingService:
    """Deterministic-hash implementation of the ``EmbeddingService`` Protocol.

    Structurally conforms to
    ``rigpa_knowsys.services.embedding_protocol.EmbeddingService`` — the
    ``@runtime_checkable`` decorator on that Protocol means we do not
    need to inherit from it (which would require a runtime cross-plugin
    import that ADR-007 forbids).

    Attributes:
        live_model_enabled: True when constructed with
            ``phase_4_live_model=True`` (or the env-driven equivalent
            via :func:`get_embedding_service`). Currently only surfaces
            a warning log — the deterministic backend serves both
            modes until Slice 4.3 wires the real fastembed +
            ``colbert-ai`` pipelines.
    """

    def __init__(
        self: LocalEmbeddingService,
        *,
        live_model_enabled: bool = False,
    ) -> None:
        self.live_model_enabled = live_model_enabled
        if live_model_enabled:
            log.warning(
                "phase_4_live_model_gate_noop",
                message=(
                    "PHASE_4_LIVE_MODEL=1 accepted but no live backend is "
                    "wired yet; serving deterministic hash embeddings. "
                    "Slice 4.3 will attach fastembed (dense) + colbert-ai "
                    "(tokens) behind this flag."
                ),
            )

    # ------------------------------------------------------------------
    # Protocol surface
    # ------------------------------------------------------------------

    async def embed(
        self: LocalEmbeddingService,
        texts: list[str],
        *,
        model: str = DEFAULT_DENSE_MODEL,
        workload_hint: WorkloadHint = "query",
    ) -> list[list[float]]:
        """Return one 768-dim unit vector per input string.

        The vector is a token-average of per-token unit vectors, giving
        RRF's dense branch a coherent notion of "documents sharing
        tokens are close in dense space" without loading any model
        weights.
        """
        del model, workload_hint  # accepted for Protocol conformance
        result: list[list[float]] = []
        for text in texts:
            tokens = _tokens(text) or ["\u2205"]
            token_vectors = [
                _bytes_to_unit_vector(_hash_bytes(tok, "dense", DENSE_EMBEDDING_DIM))
                for tok in tokens
            ]
            summed = [0.0] * DENSE_EMBEDDING_DIM
            for tv in token_vectors:
                for i, v in enumerate(tv):
                    summed[i] += v
            norm = math.sqrt(sum(v * v for v in summed))
            if norm > 0.0:
                summed = [v / norm for v in summed]
            result.append(summed)
        return result

    async def embed_tokens(
        self: LocalEmbeddingService,
        texts: list[str],
        *,
        model: str = DEFAULT_COLBERT_MODEL,
        workload_hint: WorkloadHint = "query",
    ) -> list[list[list[float]]]:
        """Return per-token 128-dim vectors per input string.

        Empty inputs yield a single sentinel token so downstream code
        (ColBERT MAX_SIM rerank) always has at least one vector to
        score against without special-casing empty strings.
        """
        del model, workload_hint  # accepted for Protocol conformance
        result: list[list[list[float]]] = []
        for text in texts:
            tokens = _tokens(text) or ["\u2205"]
            token_vectors = [
                _bytes_to_unit_vector(_hash_bytes(tok, "colbert", COLBERT_TOKEN_DIM))
                for tok in tokens
            ]
            result.append(token_vectors)
        return result

    # ------------------------------------------------------------------
    # Introspection helper — used by ``GnosisPlugin.health_check`` in
    # Slice 4.2 to expose backend identity without touching the models.
    # ------------------------------------------------------------------

    def describe(self: LocalEmbeddingService) -> dict[str, Any]:
        """Return a small dict summarising the current backend."""
        return {
            "backend": "deterministic_hash",
            "live_model_enabled": self.live_model_enabled,
            "dense_dim": DENSE_EMBEDDING_DIM,
            "colbert_dim": COLBERT_TOKEN_DIM,
            "dense_model": DEFAULT_DENSE_MODEL,
            "colbert_model": DEFAULT_COLBERT_MODEL,
        }


# ---------------------------------------------------------------------------
# Factory — used by :class:`GnosisPlugin.startup` and by any consumer
# that wants a service without having to read settings itself.
# ---------------------------------------------------------------------------


def get_embedding_service(
    *,
    live_model_enabled: bool = False,
) -> LocalEmbeddingService:
    """Return a fresh :class:`LocalEmbeddingService`.

    Kept as a plain factory (not a singleton) so tests can construct
    independent instances without needing to reset shared state. The
    plugin's ``startup`` caches the instance it constructs for use by
    ``health_check``.
    """
    return LocalEmbeddingService(live_model_enabled=live_model_enabled)
