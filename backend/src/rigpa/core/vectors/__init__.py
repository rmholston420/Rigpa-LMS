"""Vector storage abstraction (ADR-036).

This package provides a Protocol-based pluggable vector store. The default
implementation in Phase 1 is :class:`pgvector.PgVectorStore` (pgvector
extension on the Phase 1 Postgres). Production deployments that exceed the
5M-vector threshold (ADR-019, ADR-036) migrate to a Qdrant-backed
adapter by swapping the bound implementation \u2014 no caller change needed.

Public API:
    VectorStore  \u2014 the runtime-checkable Protocol any adapter must satisfy.
    PgVectorStore \u2014 the default pgvector-backed adapter (kernel default).
"""

from rigpa.core.vectors.pgvector import PgVectorStore
from rigpa.core.vectors.protocol import VectorStore

__all__ = ["PgVectorStore", "VectorStore"]
