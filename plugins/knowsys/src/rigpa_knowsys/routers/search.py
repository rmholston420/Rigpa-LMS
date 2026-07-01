"""``POST /api/v1/knowsys/search`` — three-vector retrieval endpoint (Slice 2.5).

Request::

    {"query": "how does the vault sync?", "top_k": 10}

Response::

    {
      "results": [
        {"note_id": "...", "title": "...", "score": 0.92, "snippet": "..."},
        ...
      ],
      "retrieval_duration_ms": 37,
      "degraded": false
    }

* ``top_k`` is bounded by :data:`SEARCH_MAX_TOP_K` (100). A value larger
  than that returns 422 rather than silently truncating.
* ``degraded=true`` means ``notes_embeddings`` was empty at query time
  and the pipeline collapsed to sparse-only. Callers can use this to
  surface a "sparse-only" indicator in the UI.
* The endpoint depends on an :class:`~rigpa_knowsys.services.embedding_protocol.EmbeddingService`
  implementation via FastAPI dependency injection. In production this
  is the gnosis-provided singleton (Phase 4); in tests
  ``dependency_overrides[get_embedding_service]`` swaps in a
  :class:`MockEmbeddingService`.
"""

from __future__ import annotations

import uuid
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from rigpa.core.database import get_session
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_knowsys.services.embedding_protocol import EmbeddingService
from rigpa_knowsys.services.retrieval_service import (
    CANDIDATE_LIMIT,
    DEFAULT_TOP_K,
    RERANK_LIMIT,
    search,
)

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/search", tags=["knowsys:search"])

#: Ceiling on the user-supplied ``top_k``. Kept small so a rogue caller
#: cannot force the retrieval service to hydrate hundreds of notes on a
#: single request.
SEARCH_MAX_TOP_K: int = 100


# ---------------------------------------------------------------------------
# Request / response schemas
# ---------------------------------------------------------------------------


class SearchRequest(BaseModel):
    """Body of ``POST /api/v1/knowsys/search``."""

    query: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="Free-text query. Whitespace-only strings return an empty result set.",
    )
    top_k: int = Field(
        default=DEFAULT_TOP_K,
        ge=1,
        le=SEARCH_MAX_TOP_K,
        description=(
            "Maximum number of hits to return. Bounded at "
            f"{SEARCH_MAX_TOP_K} to protect the retrieval budget."
        ),
    )


class SearchHitPayload(BaseModel):
    """One ranked hit in the response envelope."""

    note_id: uuid.UUID
    title: str
    score: float
    snippet: str


class SearchResponsePayload(BaseModel):
    """Full response envelope for ``POST /api/v1/knowsys/search``."""

    results: list[SearchHitPayload]
    retrieval_duration_ms: int = Field(
        ...,
        ge=0,
        description="Wall-clock milliseconds from request receipt to envelope return.",
    )
    degraded: bool = Field(
        default=False,
        description=(
            "True when the pipeline ran in sparse-only mode because "
            "notes_embeddings was empty at query time."
        ),
    )
    stage_timings_ms: dict[str, int] = Field(
        default_factory=dict,
        description="Per-stage timings for observability (dense_ms, sparse_ms, fusion_ms, rerank_ms).",
    )


# ---------------------------------------------------------------------------
# EmbeddingService dependency
# ---------------------------------------------------------------------------


def get_embedding_service() -> EmbeddingService:
    """Return the gnosis-provided :class:`EmbeddingService` singleton.

    Phase 2 has no gnosis binding yet — mounting this endpoint without a
    test override raises 503 so calls fail loudly rather than silently
    returning wrong results. Slice 4.x wires the real gnosis singleton
    here.
    """
    raise HTTPException(
        status_code=503,
        detail=(
            "EmbeddingService is not bound. Gnosis (Phase 4) supplies the "
            "concrete implementation; tests override this dependency."
        ),
    )


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------


@router.post(
    "",
    response_model=SearchResponsePayload,
    status_code=200,
    summary="Three-vector retrieval (dense + sparse + ColBERT rerank)",
    description=(
        "Runs the query through the three-vector pipeline: dense pgvector "
        f"cosine search (top {CANDIDATE_LIMIT}), sparse tsvector FTS "
        f"(top {CANDIDATE_LIMIT}), RRF fusion (k=60), ColBERT MAX_SIM "
        f"rerank (top {RERANK_LIMIT}). Returns the final top_k hits with "
        "per-stage timing metadata."
    ),
    responses={
        200: {"description": "Ranked results returned successfully."},
        422: {"description": "Request payload failed validation."},
        503: {"description": "EmbeddingService is not bound (Phase 4 wiring missing)."},
    },
)
async def search_notes(
    request: SearchRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    embedding_service: Annotated[EmbeddingService, Depends(get_embedding_service)],
) -> SearchResponsePayload:
    """Execute the three-vector retrieval pipeline for the incoming query."""
    response = await search(
        session,
        embedding_service,
        request.query,
        top_k=request.top_k,
    )
    return SearchResponsePayload(
        results=[
            SearchHitPayload(
                note_id=hit.note_id,
                title=hit.title,
                score=hit.score,
                snippet=hit.snippet,
            )
            for hit in response.results
        ],
        retrieval_duration_ms=response.retrieval_duration_ms,
        degraded=response.degraded,
        stage_timings_ms=response.stage_timings_ms,
    )


__all__ = [
    "SEARCH_MAX_TOP_K",
    "SearchHitPayload",
    "SearchRequest",
    "SearchResponsePayload",
    "get_embedding_service",
    "router",
]
