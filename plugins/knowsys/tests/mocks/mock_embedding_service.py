"""Deterministic :class:`EmbeddingService` implementation for unit tests.

Design goals:

* **No external model dependency.** The mock synthesises embeddings
  from ``hashlib.blake2b`` so tests run offline and are reproducible
  across machines. This mock lives under ``tests/`` and imports no
  embedding-model client — it does not violate the ADR-036 contract
  test even if the walker were to include the tests directory (which
  it does not).
* **Semantic-ish overlap.** Vectors are built from token-level hashes
  so two strings sharing tokens have partially overlapping vectors.
  This is enough for RRF fusion + ColBERT to produce plausibly-ranked
  outputs on tiny corpora without needing a real embedding model.
* **Protocol conformance.** ``isinstance(MockEmbeddingService(),
  EmbeddingService)`` is True because
  :class:`~rigpa_knowsys.services.embedding_protocol.EmbeddingService`
  is decorated ``@runtime_checkable``.
"""

from __future__ import annotations

import hashlib
import math

from rigpa_knowsys.services.embedding_protocol import (
    COLBERT_TOKEN_DIM,
    DEFAULT_COLBERT_MODEL,
    DEFAULT_DENSE_MODEL,
    DENSE_EMBEDDING_DIM,
    WorkloadHint,
)


def _tokens(text: str) -> list[str]:
    """Naive whitespace + lower tokenisation. Good enough for tests."""
    return [tok for tok in text.lower().split() if tok]


def _hash_bytes(seed: str, salt: str, length: int) -> bytes:
    """Deterministic byte sequence of ``length`` bytes for a (seed, salt) pair."""
    # blake2b with a 64-byte digest is the fastest stdlib option; we
    # chain digests to reach arbitrary lengths.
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
    """Map ``raw`` bytes to a unit-norm float vector."""
    # Interpret each byte as a signed offset in [-0.5, 0.5), then L2-normalise.
    values = [(b / 255.0) - 0.5 for b in raw]
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0.0:
        return values
    return [v / norm for v in values]


class MockEmbeddingService:
    """Deterministic hash-based stand-in for the gnosis embedding authority."""

    async def embed(
        self,
        texts: list[str],
        *,
        model: str = DEFAULT_DENSE_MODEL,
        workload_hint: WorkloadHint = "query",
    ) -> list[list[float]]:
        """Return one 768-dim unit vector per input string.

        The vector is a token-average of per-token unit vectors, giving
        RRF's dense branch a coherent notion of "documents sharing
        tokens are close in dense space".
        """
        del model, workload_hint  # accepted for Protocol conformance
        result: list[list[float]] = []
        for text in texts:
            tokens = _tokens(text) or ["\u2205"]
            token_vectors = [
                _bytes_to_unit_vector(_hash_bytes(tok, "dense", DENSE_EMBEDDING_DIM))
                for tok in tokens
            ]
            # Element-wise average, then re-normalise.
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
        self,
        texts: list[str],
        *,
        model: str = DEFAULT_COLBERT_MODEL,
        workload_hint: WorkloadHint = "query",
    ) -> list[list[list[float]]]:
        """Return per-token 128-dim vectors per input string.

        Empty inputs yield a single sentinel token so downstream code
        (ColBERT rerank) always has at least one vector to score
        against without special-casing empty strings.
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


__all__ = ["MockEmbeddingService"]
