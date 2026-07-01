"""Qdrant claim-embedding upserter (Slice 4.10).

Upserts one :class:`qdrant_client.models.PointStruct` per validated
claim into the ``rigpa_gnosis`` collection so downstream consumers
(Magi Phase 5, Forge Phase 6, VLifeOS Phase 7) can retrieve
research-thread claims by dense similarity search.

Spec ``phase-04-gnosis-plugin.md`` \u00a74.H "seam" note:

    The ``gnosis.embedding.ready`` event is emitted after successful
    upsert of all claim embeddings to the ``rigpa_gnosis`` Qdrant
    collection.

Design notes:

* **One PointStruct per claim**, keyed on ``claim_id``. The vector is
  the pre-computed ``claim.claim_embedding`` produced by SYNTHESIZE
  (Slice 4.5) \u2014 no re-embedding at DELIVER, per the "no re-embed"
  contract flagged in the Slice 4.9 reconciliation.
* **Payload fields** carry the trust/provenance metadata a downstream
  consumer needs to filter by (``thread_id``, ``source_url``,
  ``trust_tier``, ``confidence``, ``embedding_model_id``, ``text``).
  Additional fields land as Magi/Forge specify their query shapes.
* **Collection creation is idempotent**. ``ensure_collection`` uses
  ``get_collection`` + ``create_collection`` fallback so a fresh
  Qdrant instance and a warm one both work.
* **Fatal on failure** \u2014 unlike Knowsys write-back, the Qdrant upsert
  is NOT declared non-fatal in the spec. Slice 4.10 propagates
  exceptions; DELIVER catches them at the outer level so
  ``gnosis.embedding.ready`` still fires (or is suppressed) via the
  ``finally`` block per spec \u00a74.H "risk" note.
* **UUID point IDs** \u2014 Qdrant requires numeric or UUID point IDs.
  ``claim_id`` is a free-form string (``claim-01``), so we hash it to
  a UUIDv5 under the ``rigpa_gnosis.claims`` namespace to get a stable
  ID that survives resume-after-crash.
"""

from __future__ import annotations

import logging
import uuid
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from qdrant_client import AsyncQdrantClient

    from rigpa_gnosis.pipeline.schemas import Claim, ResearchReport

__all__ = [
    "CLAIM_ID_NAMESPACE",
    "QdrantClaimUpserter",
    "build_point_payload",
    "claim_point_id",
]

log = logging.getLogger(__name__)


#: UUIDv5 namespace for hashing ``claim_id`` strings to point IDs.
#: The namespace itself is derived from ``uuid.NAMESPACE_URL`` with a
#: fixed URL so the mapping is reproducible across processes.
CLAIM_ID_NAMESPACE: uuid.UUID = uuid.uuid5(
    uuid.NAMESPACE_URL, "https://rigpa.local/gnosis/claims"
)


def claim_point_id(claim_id: str) -> str:
    """Stable UUIDv5 for a ``claim_id`` string.

    Returns the string form so tests and log lines are legible. Qdrant
    accepts both str-UUID and int; we use str-UUID.
    """
    return str(uuid.uuid5(CLAIM_ID_NAMESPACE, claim_id))


def build_point_payload(claim: "Claim", *, thread_id: str) -> dict[str, Any]:
    """Build the Qdrant payload dict for one :class:`Claim`.

    Extracts provenance safely \u2014 :attr:`Claim.provenance` is typed
    ``Any`` at the schema level (Slice 4.5) but carries a
    :class:`~rigpa.protocols.provenance.ProvenanceRecord` at runtime.
    Missing fields default to ``None`` so a downstream consumer's
    filter never trips on a KeyError.
    """
    prov = claim.provenance
    return {
        "thread_id": thread_id,
        "claim_id": claim.claim_id,
        "text": claim.text,
        "source_url": (
            str(getattr(prov, "source_url", None))
            if getattr(prov, "source_url", None) is not None
            else None
        ),
        "trust_tier": getattr(prov, "trust_tier", None),
        "confidence": getattr(prov, "confidence", None),
        "embedding_model_id": getattr(prov, "embedding_model_id", None),
        "citation_index": claim.citation_index,
    }


class QdrantClaimUpserter:
    """Upsert DELIVER-stage claim embeddings into the Gnosis collection.

    Slice 4.10 uses an injected :class:`AsyncQdrantClient` \u2014 the
    kernel already owns the singleton via
    :func:`rigpa.core.qdrant.get_qdrant_client`. This class does not
    own the client's lifecycle.

    ``ensure_collection`` is idempotent: it looks the collection up
    first and only creates when absent. Vector dimension is derived
    from the first non-empty claim embedding \u2014 the SYNTHESIZE stage
    guarantees all embeddings share a dimension (they come from one
    :class:`LocalEmbeddingService` instance), so probing the first
    claim is sufficient.
    """

    def __init__(
        self,
        *,
        client: "AsyncQdrantClient",
        collection_name: str,
    ) -> None:
        self._client = client
        self._collection_name = collection_name

    @property
    def collection_name(self) -> str:
        return self._collection_name

    async def upsert_claims(
        self,
        *,
        report: "ResearchReport",
    ) -> int:
        """Upsert one point per claim in ``report.claims``.

        Returns the number of points upserted. Raises whatever
        :class:`qdrant_client` raises \u2014 the DELIVER node catches at
        the outer level so ``gnosis.embedding.ready`` can be
        suppressed on failure per spec \u00a74.H "risk" note.
        """
        # Import lazily so the module imports cleanly in environments
        # without qdrant-client installed (mypy / lint hosts).
        from qdrant_client.models import (  # noqa: PLC0415
            Distance,
            PointStruct,
            VectorParams,
        )

        # Filter to claims that actually have an embedding \u2014 the
        # SYNTHESIZE stage should populate this for every claim, but a
        # defensive skip keeps a partial-failure recovery observable
        # instead of raising VectorParams(size=0).
        embedded = [
            c for c in report.claims if c.claim_embedding
        ]
        if not embedded:
            log.info(
                "gnosis.deliver.qdrant_no_embedded_claims",
                extra={"thread_id": report.thread_id},
            )
            return 0

        dim = len(embedded[0].claim_embedding)
        await self._ensure_collection(dim=dim, Distance=Distance, VectorParams=VectorParams)

        points = [
            PointStruct(
                id=claim_point_id(c.claim_id),
                vector=list(c.claim_embedding),
                payload=build_point_payload(c, thread_id=report.thread_id),
            )
            for c in embedded
        ]

        await self._client.upsert(
            collection_name=self._collection_name,
            points=points,
            wait=True,
        )

        log.info(
            "gnosis.deliver.qdrant_upsert_ok",
            extra={
                "thread_id": report.thread_id,
                "collection": self._collection_name,
                "point_count": len(points),
                "vector_dim": dim,
            },
        )
        return len(points)

    async def _ensure_collection(
        self,
        *,
        dim: int,
        Distance: Any,  # noqa: N803 \u2014 injected qdrant enum
        VectorParams: Any,  # noqa: N803 \u2014 injected qdrant type
    ) -> None:
        """Create the collection if it doesn't already exist."""
        try:
            await self._client.get_collection(self._collection_name)
            return
        except Exception:  # noqa: BLE001 \u2014 qdrant raises UnexpectedResponse
            log.info(
                "gnosis.deliver.qdrant_creating_collection",
                extra={
                    "collection": self._collection_name,
                    "vector_dim": dim,
                },
            )

        await self._client.create_collection(
            collection_name=self._collection_name,
            vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
        )
