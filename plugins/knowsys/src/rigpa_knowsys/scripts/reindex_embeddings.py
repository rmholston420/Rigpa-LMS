"""Backfill dense embeddings for notes missing a ``NoteEmbedding`` row.

Slice 4.5 embeds note bodies *at ingest*, but notes created before this
slice landed (or ingested while the embedding provider was unbound) have no
row in ``notes_embeddings`` and therefore never contribute to the dense arm
of ``POST /api/v1/knowsys/search``. This script walks every note lacking an
embedding, embeds its body via the same gnosis :class:`EmbeddingService`,
and upserts the row — flipping those notes from sparse-only to dense-search.

Run it via ``make knowsys-reindex`` (or directly:
``uv run --project . python -m rigpa_knowsys.scripts.reindex_embeddings``).

Design:

* :func:`reindex_missing_embeddings` is the pure, unit-tested core: given a
  session + service it processes only notes without an embedding, in
  batches, using ``workload_hint="indexing"``. Safe to re-run (idempotent) —
  already-embedded notes are skipped by the ``NOT EXISTS`` filter, and any
  note embedded in a prior partial run is simply not selected again.
* :func:`main` wires the real dependencies. The embedding provider is
  resolved generically through the kernel's plugin registry (ADR-036 — the
  plugin advertising the ``"embedding"`` capability), never by importing a
  concrete model, so knowsys stays contract-clean.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import structlog
from sqlalchemy import select

from rigpa_knowsys.models import Note, NoteEmbedding

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from rigpa_knowsys.services.embedding_protocol import EmbeddingService

log = structlog.get_logger(__name__)

#: Notes embedded per ``embed`` call. Kept modest so a huge vault does not
#: build one enormous request; ``indexing`` workloads batch internally too.
DEFAULT_BATCH_SIZE: int = 32


async def _notes_without_embeddings(session: AsyncSession) -> list[Note]:
    """Return live notes that have no ``NoteEmbedding`` row yet."""
    embedded = select(NoteEmbedding.note_id)
    stmt = (
        select(Note)
        .where(Note.deleted_at.is_(None))
        .where(Note.id.not_in(embedded))
        .order_by(Note.created_at)
    )
    return list((await session.execute(stmt)).scalars().all())


async def reindex_missing_embeddings(
    session: AsyncSession,
    embedding_service: EmbeddingService,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> int:
    """Embed every note lacking a ``NoteEmbedding`` row; return the count written.

    Empty / whitespace-only bodies are skipped (no row, consistent with the
    ingest path). Batches are embedded with ``workload_hint="indexing"``.
    The whole run commits once per batch so a crash leaves prior batches
    persisted and a re-run resumes where it stopped.
    """
    pending = await _notes_without_embeddings(session)
    if not pending:
        log.info("knowsys_reindex_noop", reason="all_notes_embedded")
        return 0

    written = 0
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        # Only embed notes with real content; keep the vector list aligned
        # to the notes we actually send.
        embeddable = [note for note in batch if (note.body or "").strip()]
        if not embeddable:
            continue
        vectors = await embedding_service.embed(
            [note.body for note in embeddable],
            workload_hint="indexing",
        )
        for note, vec in zip(embeddable, vectors, strict=True):
            session.add(NoteEmbedding(note_id=note.id, embedding=list(vec)))
            written += 1
        await session.commit()
        log.info("knowsys_reindex_batch", batch_size=len(embeddable), total_written=written)

    log.info("knowsys_reindex_complete", notes_embedded=written, candidates=len(pending))
    return written


async def _resolve_embedding_service(app: object) -> EmbeddingService | None:
    """Boot the plugin registry and return the bound embedding provider.

    Reuses the exact kernel wiring (``bind_embedding_provider``) so the
    provider is resolved by capability tag, not by hard-coded plugin name.
    """
    from rigpa.plugins.embedding_wiring import bind_embedding_provider
    from rigpa.plugins.loader import setup_plugins
    from rigpa.plugins.registry import PluginRegistry

    registry = PluginRegistry()
    from rigpa.plugins.loader import discover_plugins

    discover_plugins(registry)
    await setup_plugins(registry, app)  # type: ignore[arg-type]
    bind_embedding_provider(app, registry)  # type: ignore[arg-type]
    return getattr(app.state, "embedding_service", None)  # type: ignore[attr-defined]


async def _amain() -> int:
    from fastapi import FastAPI
    from rigpa.core.database import get_session_factory

    from rigpa_knowsys.db import register_models

    register_models()
    app = FastAPI()
    service = await _resolve_embedding_service(app)
    if service is None:
        log.error("knowsys_reindex_no_provider", detail="no embedding provider bound")
        return 1

    factory = get_session_factory()
    async with factory() as session:
        count = await reindex_missing_embeddings(session, service)
    log.info("knowsys_reindex_done", notes_embedded=count)
    return 0


def main() -> None:
    """CLI entrypoint."""
    raise SystemExit(asyncio.run(_amain()))


if __name__ == "__main__":
    main()
