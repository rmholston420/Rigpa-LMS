"""Embedding-service protocol consumed by Knowsys (ADR-036).

ADR-036 designates the **gnosis** plugin as the sole embedding authority
in the Rigpa-LMS platform. Knowsys therefore *never* imports a concrete
embedding model client (``fastembed``, ``sentence_transformers``,
``openai``, ``anthropic``, ``cohere``, ``huggingface``, …); it depends
only on the runtime-checkable :class:`EmbeddingService` Protocol
declared here.

Two consumption sites:

1. Dense retrieval — :func:`EmbeddingService.embed` returns one 768-dim
   vector per input string (``bge-base-en-v1.5`` dimension per Phase 2
   §5 ``notes_embeddings.embedding``).
2. ColBERT rerank — :func:`EmbeddingService.embed_tokens` returns a
   *variable-length list of token-level 128-dim vectors* per input
   string (``colbert-v2`` shape per Slice 2.5 §4 line 341).

The Protocol keeps both methods async so gnosis can back the interface
with either a local fastembed pipeline (single-user desktop mode) or
an HTTP call to a shared embedding server (multi-user deployment).
Both call sites are IO-bound, so async makes the retrieval service's
event loop friendly on long batches.

A ``workload_hint`` argument lets gnosis apply different batching /
routing policies for query-time (single string) vs indexing-time
(hundreds of documents). ADR-036 §4 makes this a required Protocol
field.

Testing: :class:`~tests.mocks.mock_embedding_service.MockEmbeddingService`
implements this Protocol deterministically for unit tests. Any concrete
gnosis implementation is verified against this same Protocol via
``isinstance(gnosis_impl, EmbeddingService)`` in the gnosis test suite.
"""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

# ---------------------------------------------------------------------------
# Constants — canonical dimensions per Phase 2 §5 + Slice 2.5 §4 line 341.
# ---------------------------------------------------------------------------

#: Dense sentence-embedding dimension (bge-base-en-v1.5).
DENSE_EMBEDDING_DIM: int = 768

#: ColBERT-v2 token-embedding dimension.
COLBERT_TOKEN_DIM: int = 128

#: The concrete model name Knowsys asks gnosis for. Kept as a module
#: constant so retrieval_service and tests reference a single source of
#: truth for the model identity.
DEFAULT_DENSE_MODEL: str = "bge-base-en-v1.5"

#: Model identifier for the ColBERT reranker.
DEFAULT_COLBERT_MODEL: str = "colbert-v2"

#: Type alias for the ``workload_hint`` argument. ``"query"`` is the
#: single-string, latency-sensitive path used by retrieval; ``"indexing"``
#: is the batched, throughput-oriented path used at ingest / reindex.
WorkloadHint = Literal["query", "indexing", "embedding"]


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


@runtime_checkable
class EmbeddingService(Protocol):
    """Contract for the gnosis embedding authority.

    Knowsys consumes only this Protocol; the concrete implementation
    lives in the ``gnosis`` plugin (Phase 4). Two methods are exposed:

    * :meth:`embed` — dense sentence embeddings for pgvector cosine
      search. Returns one 768-dim vector per input.
    * :meth:`embed_tokens` — token-level embeddings for ColBERT MAX_SIM
      reranking. Returns a list of variable-length token-vector lists,
      one list per input.
    """

    async def embed(
        self,
        texts: list[str],
        *,
        model: str = DEFAULT_DENSE_MODEL,
        workload_hint: WorkloadHint = "query",
    ) -> list[list[float]]:
        """Return a dense embedding per input string.

        Args:
            texts: Non-empty list of input strings.
            model: Model identifier. Defaults to
                :data:`DEFAULT_DENSE_MODEL` (bge-base-en-v1.5).
            workload_hint: ``"query"`` for single-string retrieval hot
                path; ``"indexing"`` for batched write-time embedding.

        Returns:
            One list of ``DENSE_EMBEDDING_DIM`` floats per input, in the
            same order as ``texts``.
        """
        ...

    async def embed_tokens(
        self,
        texts: list[str],
        *,
        model: str = DEFAULT_COLBERT_MODEL,
        workload_hint: WorkloadHint = "query",
    ) -> list[list[list[float]]]:
        """Return per-token embeddings per input string (ColBERT).

        Args:
            texts: Non-empty list of input strings.
            model: Model identifier. Defaults to
                :data:`DEFAULT_COLBERT_MODEL` (colbert-v2).
            workload_hint: See :meth:`embed`.

        Returns:
            One list of token vectors per input. Each token vector has
            ``COLBERT_TOKEN_DIM`` floats. The number of token vectors
            per input is variable and controlled by the concrete
            tokenizer.
        """
        ...


__all__ = [
    "COLBERT_TOKEN_DIM",
    "DEFAULT_COLBERT_MODEL",
    "DEFAULT_DENSE_MODEL",
    "DENSE_EMBEDDING_DIM",
    "EmbeddingService",
    "WorkloadHint",
]
