"""Deterministic ``EmbeddingService`` implementation for cross-check tests.

This mock is intentionally re-implemented in the Gnosis test tree
rather than imported from ``rigpa_knowsys.tests.mocks``. Two reasons:

1. **ADR-007 discipline.** Even test-tree cross-plugin imports create
   a latent coupling — if Knowsys moves its mock or renames the module,
   Gnosis tests break for reasons unrelated to Gnosis's own contract.
2. **Independent reference.** Slice 4.2's key acceptance test compares
   :class:`LocalEmbeddingService` output against an independently
   written deterministic reference to prove the hash pipeline is
   internally consistent — same tokens, same seed, same bytes.

The implementation mirrors the Knowsys mock verbatim so the two
services produce byte-identical output for identical inputs. That
identity is asserted by
:py:func:`tests.test_local_embedding_service.test_output_matches_reference_mock`.
"""

from __future__ import annotations

import hashlib
import math
from typing import Literal

DENSE_EMBEDDING_DIM: int = 768
COLBERT_TOKEN_DIM: int = 128
DEFAULT_DENSE_MODEL: str = "bge-base-en-v1.5"
DEFAULT_COLBERT_MODEL: str = "colbert-v2"
WorkloadHint = Literal["query", "indexing", "embedding"]


def _tokens(text: str) -> list[str]:
    return [tok for tok in text.lower().split() if tok]


def _hash_bytes(seed: str, salt: str, length: int) -> bytes:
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
    values = [(b / 255.0) - 0.5 for b in raw]
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0.0:
        return values
    return [v / norm for v in values]


class HashEmbeddingService:
    """Deterministic hash-based stand-in for the Gnosis embedding authority."""

    async def embed(
        self,
        texts: list[str],
        *,
        model: str = DEFAULT_DENSE_MODEL,
        workload_hint: WorkloadHint = "query",
    ) -> list[list[float]]:
        del model, workload_hint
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
        self,
        texts: list[str],
        *,
        model: str = DEFAULT_COLBERT_MODEL,
        workload_hint: WorkloadHint = "query",
    ) -> list[list[list[float]]]:
        del model, workload_hint
        result: list[list[list[float]]] = []
        for text in texts:
            tokens = _tokens(text) or ["\u2205"]
            token_vectors = [
                _bytes_to_unit_vector(_hash_bytes(tok, "colbert", COLBERT_TOKEN_DIM))
                for tok in tokens
            ]
            result.append(token_vectors)
        return result


__all__ = ["HashEmbeddingService"]
