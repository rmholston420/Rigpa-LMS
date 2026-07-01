"""``gnosis.embedding.ready`` — Phase 4 Gnosis "new knowledge indexed" event.

Emitted by the DELIVER stage after every claim embedding for a thread
has been successfully upserted to the ``rigpa_gnosis`` Qdrant
collection. Downstream consumers (Magi, Forge, VLifeOS) use it to
trigger cross-plugin re-indexing / recommendation refreshes.

Slice 4.9 introduces the payload and registers it. The Qdrant upsert
itself lands with Slice 4.10 per the D30 debt entry — until then, the
DELIVER node emits neither a Qdrant write nor this event. The schema is
frozen now so cross-plugin consumers (Magi Phase 5, Forge Phase 6) can
already code against the contract.

Schema version pinned at 1.0.0 per phase-04-gnosis-plugin.md §6
(line 669).
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["EmbeddingReadyPayload"]


class EmbeddingReadyPayload(BaseModel):
    """``gnosis.embedding.ready`` — every claim for a thread is now searchable.

    ADR-042 event schema. ``extra="forbid"`` catches typos in emitters
    before the envelope reaches the outbox.

    Attributes:
        thread_id: The ``research_threads.thread_id`` for this pipeline
            invocation. Consumers correlate with the ``ResearchReport``
            HTTP response body via this key.
        claim_count: How many claim embeddings were upserted to the
            collection for this thread. Zero-claim reports still emit
            the event (with ``claim_count=0``) so consumers can
            distinguish "no new knowledge" from "pipeline never reached
            DELIVER".
        collection_name: Qdrant collection the embeddings were written
            to. Frozen to ``"rigpa_gnosis"`` in production; overridable
            in tests. Left as a plain string so future collection
            sharding does not force a schema bump.
        model_id: Embedding model identifier used (e.g.
            ``"BAAI/bge-base-en-v1.5"``). Consumers must re-embed with
            the same model to compare cosines.
        emitted_at: Wall-clock timestamp (UTC, tz-aware) recorded at
            envelope creation, *after* the Qdrant upsert has been
            confirmed (spec §4.H line 427 — the ``finally`` block
            pattern).
        payload_version: ADR-042 payload schema version. Pinned to
            ``1`` in Slice 4.9; bump on breaking payload changes.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    thread_id: str = Field(min_length=1, description="research_threads.thread_id")
    claim_count: int = Field(ge=0)
    collection_name: str = Field(min_length=1, max_length=128)
    model_id: str = Field(min_length=1, max_length=128)
    emitted_at: datetime
    payload_version: int = Field(default=1, ge=1)
