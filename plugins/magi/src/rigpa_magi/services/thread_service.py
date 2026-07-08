"""``ThreadService`` — CRUD + principal-scoped access for ``magi_threads`` (Slice 5.9).

Every read is scoped by ``principal_id`` so a caller can never observe another
principal's thread (ADR-007 logical isolation — there is no DB FK, so the scope
check is enforced in the query predicate, not the schema).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select, update

from rigpa_magi.models import MagiThread

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["ThreadService"]


class ThreadService:
    """Create, fetch, touch and archive conversation threads.

    The service flushes (never commits) so callers compose several writes in one
    transaction; the session owner (the ``get_session`` dependency or the
    persistence seam) commits.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_thread(
        self, principal_id: uuid.UUID, title: str | None = None
    ) -> MagiThread:
        """Insert a new thread owned by ``principal_id`` and return it."""
        thread = MagiThread(principal_id=principal_id, title=title)
        self._session.add(thread)
        await self._session.flush()
        return thread

    async def get_thread(
        self, thread_id: uuid.UUID, principal_id: uuid.UUID
    ) -> MagiThread | None:
        """Return the thread iff it exists AND belongs to ``principal_id``.

        A principal mismatch returns ``None`` (no cross-principal leak) — it is
        indistinguishable from "thread does not exist" by design.
        """
        stmt = select(MagiThread).where(
            MagiThread.id == thread_id,
            MagiThread.principal_id == principal_id,
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()


    async def exists_anywhere(self, thread_id: uuid.UUID) -> bool:
        """Return True if *any* thread with this id exists (regardless of principal).

        Used by the messages endpoint to distinguish a genuinely new client-
        generated thread id (return empty page) from a cross-principal access
        attempt (return 404).
        """
        result = await self._session.execute(
            select(MagiThread.id).where(MagiThread.id == thread_id).limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def touch(self, thread_id: uuid.UUID) -> None:
        """Bump ``updated_at`` to now (called when a new turn lands)."""
        stmt = (
            update(MagiThread)
            .where(MagiThread.id == thread_id)
            .values(updated_at=datetime.now(UTC))
        )
        await self._session.execute(stmt)

    async def archive(self, thread_id: uuid.UUID) -> None:
        """Soft-delete the thread by stamping ``archived_at`` with now."""
        stmt = (
            update(MagiThread)
            .where(MagiThread.id == thread_id)
            .values(archived_at=datetime.now(UTC))
        )
        await self._session.execute(stmt)
