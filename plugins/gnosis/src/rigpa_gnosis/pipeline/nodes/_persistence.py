"""Shared persistence helpers for the pipeline stage nodes.

The Gnosis research graph shares a single ``AsyncSession`` across all six
stages (see ``rigpa.domains.gnosis.pipeline.run_research_pipeline``), and the
kernel session factory is configured with ``autoflush=False``
(``rigpa.core.database.AsyncSessionLocal``). That combination is the reason
thread creation must live in one place:

* Multiple stages (SCOPE, SEARCH, DELIVER) each ensure the
  ``research_threads`` row exists before writing their ``research_stages`` row.
* With ``autoflush=False``, a thread ``session.add``-ed by an earlier stage
  stays *pending* (unflushed) and is therefore invisible to a later stage's
  ``session.get(ResearchThread, thread_id)`` SELECT — so every stage would add
  a **new** ``ResearchThread`` with the same primary key. All of those pending
  inserts then flush together at commit, producing a single ``executemany``
  batch of identical ``(thread_id, ...)`` tuples → ``UniqueViolationError`` on
  ``research_threads_pkey``.

:func:`get_or_create_thread` fixes this by flushing immediately after the
insert, so the row becomes persistent (and enters the session identity map)
the moment it is created. Every subsequent stage's ``session.get`` then finds
it — guaranteeing the thread is inserted exactly once per run and that
re-persisting the same ``thread_id`` (retries, or a stage re-run against an
already-committed row) never collides on the primary key.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rigpa_gnosis.models.research import ResearchThread

if TYPE_CHECKING:
    from datetime import datetime

    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["get_or_create_thread"]


async def get_or_create_thread(
    session: AsyncSession,
    *,
    thread_id: str,
    raw_query: str,
    now: datetime,
) -> ResearchThread:
    """Return the ``research_threads`` row for ``thread_id``, creating it once.

    Idempotent and single-shot across stages and re-runs: on a cache/identity
    miss it inserts the row and ``flush``-es so the row is persistent before
    returning. Callers that need to bump ``updated_at`` should do so on the
    returned instance.
    """
    thread = await session.get(ResearchThread, thread_id)
    if thread is None:
        thread = ResearchThread(
            thread_id=thread_id,
            raw_query=raw_query,
            created_at=now,
            updated_at=now,
        )
        session.add(thread)
        # Flush now so the INSERT is emitted within the shared transaction
        # and the row enters the identity map — later stages' session.get
        # will find it instead of adding a duplicate (autoflush=False).
        await session.flush()
    return thread
