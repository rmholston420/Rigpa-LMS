"""Three-vector retrieval service (Slice 2.5).

Pipeline for ``POST /api/v1/knowsys/search``::

    query -> embedding_service.embed([query])            # 768-dim dense
          -> DENSE   candidates via pgvector cosine (top 50)
          -> SPARSE  candidates via tsvector @@ plainto_tsquery (top 50)
          -> RRF fusion of the two ranked lists (top 50 fused)
          -> embedding_service.embed_tokens([query])     # ColBERT tokens
          -> ColBERT MAX_SIM rerank (returns final top_k)

Design notes:

* **Dialect-aware candidate retrieval.** On Postgres we lean on
  pgvector's ``<=>`` cosine-distance operator and ``tsvector @@
  plainto_tsquery`` for FTS. On SQLite (unit-test path) we degrade to
  a Python-side scorer: dense candidates rank by cosine similarity of
  the query vector against every stored ``NoteEmbedding.embedding``,
  sparse candidates rank by naive substring count against
  ``Note.body``. This is intentionally a *test-time* fallback — the
  production path never hits SQLite (ADR-007 forbids production
  SQLite writes).
* **Degraded fallback.** If ``notes_embeddings`` is empty (fresh DB,
  or gnosis has not yet embedded any notes), the dense list is
  empty; RRF collapses to the sparse list; the returned envelope
  carries ``degraded=True`` so callers can surface the state to the
  user. Phase 2 §7 chaos test
  ``test_search_returns_degraded_results_when_embeddings_missing``
  pins this behaviour.
* **ColBERT rerank ceiling.** Slice 2.5 §4 line 341 caps rerank at
  the top-50 fused candidates; we then truncate to the user's
  ``top_k``.
* **Wall-clock timing.** ``time.perf_counter`` bracketed around the
  entire pipeline yields the ``retrieval_duration_ms`` field in the
  response envelope. Used by the p99 latency acceptance test.
* **ADR-036 compliance.** This file imports only
  :class:`~rigpa_knowsys.services.embedding_protocol.EmbeddingService`
  — never fastembed / sentence_transformers / openai / etc. The
  contract test :func:`test_no_direct_embedding_model_import`
  enforces this via AST inspection.
"""

from __future__ import annotations

import math
import time
import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import structlog
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_knowsys.models import Note, NoteEmbedding
from rigpa_knowsys.services.colbert_rerank import ColbertCandidate, rerank
from rigpa_knowsys.services.embedding_protocol import (
    COLBERT_TOKEN_DIM,
    DEFAULT_COLBERT_MODEL,
    DEFAULT_DENSE_MODEL,
    DENSE_EMBEDDING_DIM,
    EmbeddingService,
)
from rigpa_knowsys.services.rrf import RRF_K_DEFAULT, reciprocal_rank_fusion

if TYPE_CHECKING:  # pragma: no cover — import-time optimisation only
    from collections.abc import Sequence

log = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Public constants — visible ceilings for callers and tests.
# ---------------------------------------------------------------------------

#: Candidate ceiling per branch of the three-vector pipeline before
#: fusion. Both the dense and sparse branches independently retrieve up
#: to this many candidates.
CANDIDATE_LIMIT: int = 50

#: Rerank ceiling — the top-N fused candidates that get run through
#: ColBERT MAX_SIM. Slice 2.5 §4 line 341: "top-50 candidates".
RERANK_LIMIT: int = 50

#: Snippet length (in characters) trimmed from the note body for the
#: response payload. Kept short so a top-10 result set fits in a
#: single JSON kilobyte.
SNIPPET_MAX_CHARS: int = 240

#: Default top_k for the search endpoint (Slice 2.5 §4 line 336).
DEFAULT_TOP_K: int = 10


# ---------------------------------------------------------------------------
# Response dataclasses — the router serialises these to Pydantic models.
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SearchHit:
    """A single ranked result."""

    note_id: uuid.UUID
    title: str
    score: float
    snippet: str


@dataclass(frozen=True, slots=True)
class SearchResponse:
    """Search envelope: ranked hits + timing + degraded flag."""

    results: list[SearchHit]
    retrieval_duration_ms: int
    degraded: bool = False
    #: Per-stage timings in milliseconds. Populated for observability
    #: and the p99 acceptance test's "warm-up" heuristic.
    stage_timings_ms: dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _snippet(body: str, max_chars: int = SNIPPET_MAX_CHARS) -> str:
    """Return a whitespace-collapsed snippet of at most ``max_chars`` characters."""
    collapsed = " ".join(body.split())
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 1].rstrip() + "\u2026"


def _cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity between two equal-length vectors (test path)."""
    if len(a) != len(b):
        return 0.0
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


async def _dense_candidates_postgres(
    session: AsyncSession,
    query_vector: list[float],
    *,
    limit: int,
) -> list[uuid.UUID]:
    """Retrieve top-``limit`` note ids by pgvector cosine distance."""
    # Cast the Python list to pgvector at the driver level. SQLAlchemy
    # sees a plain literal ``:query`` bind param; the pgvector-sqlalchemy
    # adapter installed for :class:`NoteEmbedding.embedding` handles the
    # array-to-vector conversion during parameter binding.
    stmt = (
        select(NoteEmbedding.note_id)
        .order_by(NoteEmbedding.embedding.cosine_distance(query_vector))
        .limit(limit)
    )
    rows = (await session.execute(stmt)).scalars().all()
    return list(rows)


async def _dense_candidates_sqlite(
    session: AsyncSession,
    query_vector: list[float],
    *,
    limit: int,
) -> list[uuid.UUID]:
    """SQLite fallback: rank in Python (test-only path).

    SQLite has no pgvector operator; the embedding column is stored as
    BLOB (see ``test_ingest`` SQLite shim). We hydrate the raw list on
    the ORM instance and score in Python. This is O(n) in the total
    embedding count — acceptable for tests but never used in prod.
    """
    stmt = select(NoteEmbedding.note_id, NoteEmbedding.embedding)
    rows = (await session.execute(stmt)).all()
    scored: list[tuple[uuid.UUID, float]] = []
    for note_id, embedding in rows:
        # pgvector.sqlalchemy stores as list[float]; SQLite may return
        # bytes or None depending on how the test seeded the row.
        vec = list(embedding) if embedding is not None else None
        if vec is None or len(vec) != len(query_vector):
            continue
        scored.append((note_id, _cosine_similarity(query_vector, vec)))
    scored.sort(key=lambda pair: (-pair[1], repr(pair[0])))
    return [note_id for note_id, _ in scored[:limit]]


async def _sparse_candidates_postgres(
    session: AsyncSession,
    query_text: str,
    *,
    limit: int,
) -> list[uuid.UUID]:
    """Retrieve top-``limit`` note ids by tsvector rank."""
    # ``plainto_tsquery`` handles user-supplied strings safely (Postgres
    # sanitises operators). Rank by ts_rank so shorter matches with
    # higher term density come first. Bind the query as a parameter to
    # avoid SQL injection via string interpolation.
    stmt = (
        select(Note.id)
        .where(text("body_tsv @@ plainto_tsquery('english', :q)"))
        .order_by(text("ts_rank(body_tsv, plainto_tsquery('english', :q)) DESC"))
        .limit(limit)
    )
    rows = (await session.execute(stmt, {"q": query_text})).scalars().all()
    return list(rows)


async def _sparse_candidates_sqlite(
    session: AsyncSession,
    query_text: str,
    *,
    limit: int,
) -> list[uuid.UUID]:
    """SQLite fallback: naive case-insensitive substring rank."""
    # LIKE '%…%' is not sargable but this is a test-only path over tiny
    # corpora. Rank by count of query token occurrences in body.
    tokens = [tok for tok in query_text.lower().split() if tok]
    if not tokens:
        return []

    stmt = select(Note.id, Note.body).where(Note.deleted_at.is_(None))
    rows = (await session.execute(stmt)).all()
    scored: list[tuple[uuid.UUID, int]] = []
    for note_id, body in rows:
        body_lower = (body or "").lower()
        score = sum(body_lower.count(tok) for tok in tokens)
        if score > 0:
            scored.append((note_id, score))
    scored.sort(key=lambda pair: (-pair[1], repr(pair[0])))
    return [note_id for note_id, _ in scored[:limit]]


async def _hydrate_notes(
    session: AsyncSession,
    note_ids: Sequence[uuid.UUID],
) -> dict[uuid.UUID, Note]:
    """Load ``Note`` rows for the given ids in a single query."""
    if not note_ids:
        return {}
    stmt = select(Note).where(Note.id.in_(list(note_ids)))
    rows = (await session.execute(stmt)).scalars().all()
    return {n.id: n for n in rows}


async def _has_any_embeddings(session: AsyncSession) -> bool:
    """Cheap check used to short-circuit the degraded-mode branch."""
    stmt = select(func.count()).select_from(NoteEmbedding)
    total = (await session.execute(stmt)).scalar_one()
    return int(total) > 0


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


async def search(
    session: AsyncSession,
    embedding_service: EmbeddingService,
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
    candidate_limit: int = CANDIDATE_LIMIT,
    rerank_limit: int = RERANK_LIMIT,
    rrf_k: int = RRF_K_DEFAULT,
) -> SearchResponse:
    """Execute the three-vector retrieval pipeline for ``query``.

    Args:
        session: Async SQLAlchemy session bound to the Knowsys DB.
        embedding_service: Gnosis embedding authority (Phase 4). Under
            test, a :class:`MockEmbeddingService` fulfils the Protocol.
        query: Raw user query string. Empty / whitespace-only queries
            return an empty result set immediately.
        top_k: Final number of hits to return.
        candidate_limit: Per-branch candidate ceiling.
        rerank_limit: Max fused candidates to run through ColBERT.
        rrf_k: RRF smoothing constant (see :mod:`.rrf`).

    Returns:
        :class:`SearchResponse` envelope.
    """
    started = time.perf_counter()
    stage_timings: dict[str, int] = {}
    query_stripped = query.strip()
    if not query_stripped:
        elapsed = int((time.perf_counter() - started) * 1000)
        return SearchResponse(
            results=[],
            retrieval_duration_ms=elapsed,
            degraded=False,
            stage_timings_ms={},
        )

    dialect_name = session.bind.dialect.name if session.bind is not None else "postgresql"

    # ── Stage 1: dense embedding + dense candidate retrieval ─────────────
    dense_started = time.perf_counter()
    have_embeddings = await _has_any_embeddings(session)
    dense_ids: list[uuid.UUID] = []
    degraded = False
    if have_embeddings:
        dense_vectors = await embedding_service.embed(
            [query_stripped],
            model=DEFAULT_DENSE_MODEL,
            workload_hint="query",
        )
        query_vector = list(dense_vectors[0])
        if len(query_vector) != DENSE_EMBEDDING_DIM:  # pragma: no cover — defensive
            raise ValueError(
                f"embedding_service returned dim={len(query_vector)}, "
                f"expected {DENSE_EMBEDDING_DIM}"
            )
        if dialect_name == "postgresql":
            dense_ids = await _dense_candidates_postgres(
                session, query_vector, limit=candidate_limit
            )
        else:
            dense_ids = await _dense_candidates_sqlite(session, query_vector, limit=candidate_limit)
    else:
        # No embeddings ⇒ pipeline degrades to sparse-only. See §7 chaos
        # test ``test_search_returns_degraded_results_when_embeddings_missing``.
        degraded = True
    stage_timings["dense_ms"] = int((time.perf_counter() - dense_started) * 1000)

    # ── Stage 2: sparse candidate retrieval ─────────────────────────────
    sparse_started = time.perf_counter()
    if dialect_name == "postgresql":
        sparse_ids = await _sparse_candidates_postgres(
            session, query_stripped, limit=candidate_limit
        )
    else:
        sparse_ids = await _sparse_candidates_sqlite(session, query_stripped, limit=candidate_limit)
    stage_timings["sparse_ms"] = int((time.perf_counter() - sparse_started) * 1000)

    # ── Stage 3: RRF fusion ─────────────────────────────────────────────
    fusion_started = time.perf_counter()
    fused = reciprocal_rank_fusion([dense_ids, sparse_ids], k=rrf_k)
    fused_top = fused[:rerank_limit]
    stage_timings["fusion_ms"] = int((time.perf_counter() - fusion_started) * 1000)

    if not fused_top:
        elapsed = int((time.perf_counter() - started) * 1000)
        return SearchResponse(
            results=[],
            retrieval_duration_ms=elapsed,
            degraded=degraded,
            stage_timings_ms=stage_timings,
        )

    # ── Stage 4: ColBERT MAX_SIM rerank ────────────────────────────────
    rerank_started = time.perf_counter()
    fused_ids = [item.identifier for item in fused_top]
    fused_scores = {item.identifier: item.score for item in fused_top}

    # Hydrate the notes so we have body text for ColBERT + snippet.
    notes_by_id = await _hydrate_notes(session, fused_ids)

    # Fetch the query's token embeddings + each candidate's token
    # embeddings from the embedding service. The service is responsible
    # for tokenisation and returning ``COLBERT_TOKEN_DIM``-dim vectors.
    query_token_lists = await embedding_service.embed_tokens(
        [query_stripped],
        model=DEFAULT_COLBERT_MODEL,
        workload_hint="query",
    )
    query_tokens = query_token_lists[0]
    if query_tokens and len(query_tokens[0]) != COLBERT_TOKEN_DIM:  # pragma: no cover
        raise ValueError(
            f"embedding_service returned colbert dim={len(query_tokens[0])}, "
            f"expected {COLBERT_TOKEN_DIM}"
        )

    # Candidate token embeddings are fetched in the same batch order as
    # ``fused_ids`` so we can zip them together below. We use the note
    # body (or title if body empty) as the text input to embed_tokens.
    candidate_texts = [
        (notes_by_id[nid].body or notes_by_id[nid].title) for nid in fused_ids if nid in notes_by_id
    ]
    known_ids = [nid for nid in fused_ids if nid in notes_by_id]
    candidate_token_lists: list[list[list[float]]] = []
    if candidate_texts:
        candidate_token_lists = await embedding_service.embed_tokens(
            candidate_texts,
            model=DEFAULT_COLBERT_MODEL,
            workload_hint="query",
        )

    candidates = [
        ColbertCandidate(identifier=nid, token_embeddings=toks)
        for nid, toks in zip(known_ids, candidate_token_lists, strict=True)
    ]
    reranked = rerank(query_tokens, candidates, top_k=top_k)
    stage_timings["rerank_ms"] = int((time.perf_counter() - rerank_started) * 1000)

    # ── Stage 5: envelope assembly ──────────────────────────────────────
    hits: list[SearchHit] = []
    for item in reranked:
        note = notes_by_id.get(item.identifier)
        if note is None:  # pragma: no cover — hydrated in bulk above
            continue
        # Blend ColBERT and RRF into a stable final score so ties are
        # broken consistently. ColBERT dominates when both signals
        # disagree; RRF acts as a soft prior.
        combined = item.score + fused_scores.get(item.identifier, 0.0) * 0.1
        hits.append(
            SearchHit(
                note_id=note.id,
                title=note.title,
                score=combined,
                snippet=_snippet(note.body or ""),
            )
        )

    elapsed = int((time.perf_counter() - started) * 1000)
    log.info(
        "knowsys_search",
        query_len=len(query_stripped),
        dense_candidates=len(dense_ids),
        sparse_candidates=len(sparse_ids),
        fused=len(fused_top),
        returned=len(hits),
        duration_ms=elapsed,
        degraded=degraded,
    )
    return SearchResponse(
        results=hits,
        retrieval_duration_ms=elapsed,
        degraded=degraded,
        stage_timings_ms=stage_timings,
    )


__all__ = [
    "CANDIDATE_LIMIT",
    "DEFAULT_TOP_K",
    "RERANK_LIMIT",
    "SNIPPET_MAX_CHARS",
    "SearchHit",
    "SearchResponse",
    "search",
]
