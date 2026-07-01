"""ColBERT MAX_SIM reranker (Slice 2.5 §4 line 341 + 349).

Given a *query* represented as a list of token embeddings ``q_1..q_n``
and a *candidate document* represented as a list of token embeddings
``d_1..d_m``, ColBERT's late-interaction score is::

    MAX_SIM(query, doc) = sum_{i=1..n} max_{j=1..m}  sim(q_i, d_j)

where ``sim`` is cosine similarity between two ``COLBERT_TOKEN_DIM``
vectors. Intuition: for every query token, find the single most
similar document token; sum those maxima.

Design constraints for Slice 2.5:

* **Pure Python + math, no numpy dep.** The knowsys plugin's runtime
  dependency footprint stays minimal — the retrieval service still
  needs to import cleanly in the Alembic env where numpy is not
  installed. Vector sizes here (128-dim × O(64) tokens) are well
  within Python-loop performance for a per-query rerank.
* **No embedding-model imports.** ADR-036: Knowsys never imports
  fastembed / sentence_transformers / etc. Token embeddings arrive
  from :class:`~rigpa_knowsys.services.embedding_protocol.EmbeddingService`.
* **Deterministic + fixture-friendly.** Given identical inputs, output
  ordering is stable so unit tests can pin exact top-N documents.

Slice 2.5 §4 line 341 specifies reranking over the top-50 fused
candidates; that ceiling lives in the retrieval service (this module
happily reranks any candidate count the caller passes).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ColbertCandidate[IdT]:
    """A candidate document with its token-level ColBERT embeddings."""

    identifier: IdT
    token_embeddings: Sequence[Sequence[float]]


@dataclass(frozen=True, slots=True)
class RerankedItem[IdT]:
    """Rerank output: identifier plus its MAX_SIM score."""

    identifier: IdT
    score: float


# ---------------------------------------------------------------------------
# Vector helpers — pure Python, minimal footprint.
# ---------------------------------------------------------------------------


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    """Return cosine similarity between two equal-length vectors.

    Returns ``0.0`` if either vector has zero norm (undefined cosine).
    Length mismatch raises ``ValueError`` to catch caller bugs early.
    """
    if len(a) != len(b):
        raise ValueError(f"vector length mismatch: {len(a)} vs {len(b)}")

    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b, strict=True):
        dot += x * y
        norm_a += x * x
        norm_b += y * y

    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


def _max_sim(
    query_tokens: Sequence[Sequence[float]],
    doc_tokens: Sequence[Sequence[float]],
) -> float:
    """Compute the ColBERT MAX_SIM score for one (query, doc) pair.

    For each query token, take the max cosine similarity across all
    doc tokens, then sum those maxima. A doc with no tokens scores 0;
    a query with no tokens scores 0.
    """
    if not query_tokens or not doc_tokens:
        return 0.0

    total = 0.0
    for q_tok in query_tokens:
        best = -1.0
        for d_tok in doc_tokens:
            sim = _cosine(q_tok, d_tok)
            if sim > best:
                best = sim
        total += best
    return total


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def rerank[IdT](
    query_tokens: Sequence[Sequence[float]],
    candidates: Sequence[ColbertCandidate[IdT]],
    *,
    top_k: int | None = None,
) -> list[RerankedItem[IdT]]:
    """Rerank ``candidates`` by MAX_SIM against ``query_tokens``.

    Args:
        query_tokens: Token-level ColBERT embeddings for the query
            string. Each token is a fixed-length vector; the caller
            (retrieval service) guarantees this matches
            :data:`~rigpa_knowsys.services.embedding_protocol.COLBERT_TOKEN_DIM`.
        candidates: Candidate documents to rerank, each carrying
            their own token-level embeddings.
        top_k: If provided, truncate the output to the top ``top_k``
            documents. ``None`` returns all candidates in reranked
            order.

    Returns:
        List of :class:`RerankedItem` in descending MAX_SIM order.
        Ties break on the input order (Python's ``sorted`` is stable).
    """
    scored: list[RerankedItem[IdT]] = []
    for candidate in candidates:
        score = _max_sim(query_tokens, candidate.token_embeddings)
        scored.append(RerankedItem(identifier=candidate.identifier, score=score))

    scored.sort(key=lambda item: item.score, reverse=True)

    if top_k is not None and top_k >= 0:
        scored = scored[:top_k]

    return scored


__all__ = [
    "ColbertCandidate",
    "RerankedItem",
    "rerank",
]
