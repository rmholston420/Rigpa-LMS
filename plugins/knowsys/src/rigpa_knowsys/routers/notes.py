"""GET /api/v1/knowsys/notes — paginated note list (Phase 2 Option B)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from rigpa.core.database import get_session
from sqlalchemy import or_, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from rigpa_knowsys.models.note import Note

router = APIRouter(prefix="/notes", tags=["knowsys:notes"])


class NoteSummary(BaseModel):
    id: uuid.UUID
    title: str
    updated_at: datetime

    model_config = {"from_attributes": True}


class NoteListResponse(BaseModel):
    items: list[NoteSummary]
    next_cursor: uuid.UUID | None


@router.get("", response_model=NoteListResponse)
async def list_notes(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: uuid.UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_session),
) -> NoteListResponse:
    """Return a cursor-paginated list of non-deleted notes, newest first."""
    stmt = (
        select(Note)
        .where(Note.deleted_at.is_(None))
        .order_by(Note.updated_at.desc(), Note.id.desc())
        .limit(limit + 1)
    )
    if cursor is not None:
        cursor_row = await session.get(Note, cursor)
        if cursor_row is not None:
            stmt = stmt.where(
                or_(
                    Note.updated_at < cursor_row.updated_at,
                    and_(
                        Note.updated_at == cursor_row.updated_at,
                        Note.id < cursor,
                    ),
                )
            )
    rows = (await session.execute(stmt)).scalars().all()
    has_more = len(rows) > limit
    items = [
        NoteSummary(id=r.id, title=r.title, updated_at=r.updated_at)
        for r in rows[:limit]
    ]
    next_cursor = items[-1].id if has_more else None
    return NoteListResponse(items=items, next_cursor=next_cursor)


__all__ = ["router", "NoteListResponse", "NoteSummary"]
