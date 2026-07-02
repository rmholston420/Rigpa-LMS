"""``MessageService`` — append + keyset-paginated history for ``magi_messages`` (Slice 5.9).

History reads are strictly thread-isolated (``WHERE thread_id = :id`` only) and
newest-first (``created_at DESC, id DESC``). Pagination is keyset/cursor based:
the opaque cursor encodes the last ``(created_at, id)`` seen, so page boundaries
never drift or duplicate under concurrent inserts the way OFFSET would.
"""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import and_, or_, select

from rigpa_magi.models import MagiMessage

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["MessagePage", "MessageService", "DEFAULT_LIMIT", "MAX_LIMIT"]

#: Default page size when the caller supplies no limit.
DEFAULT_LIMIT = 50
#: Hard ceiling — a caller cannot request an unbounded page.
MAX_LIMIT = 200


@dataclass(frozen=True, slots=True)
class MessagePage:
    """One page of history plus the cursor to fetch the next (older) page.

    ``next_cursor`` is ``None`` when the page is the last one.
    """

    messages: list[MagiMessage]
    next_cursor: str | None


def _encode_cursor(created_at: datetime, message_id: uuid.UUID) -> str:
    """Encode a ``(created_at, id)`` keyset position as an opaque token."""
    raw = json.dumps({"created_at": created_at.isoformat(), "id": str(message_id)})
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    """Decode an opaque cursor back into its ``(created_at, id)`` position.

    :raises ValueError: if the cursor is malformed (caller maps this to HTTP 400).
    """
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        data: dict[str, Any] = json.loads(raw)
        return datetime.fromisoformat(data["created_at"]), uuid.UUID(data["id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"invalid cursor: {cursor!r}") from exc


class MessageService:
    """Append turns and read thread-isolated, cursor-paginated history."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def append_message(
        self,
        thread_id: uuid.UUID,
        role: str,
        content: str,
        evidence_refs: Any | None = None,
        tone_directive: Any | None = None,
    ) -> MagiMessage:
        """Append one turn to ``thread_id`` and return the persisted row."""
        message = MagiMessage(
            thread_id=thread_id,
            role=role,
            content=content,
            evidence_refs=evidence_refs,
            tone_directive=tone_directive,
        )
        self._session.add(message)
        await self._session.flush()
        return message

    async def get_history(
        self,
        thread_id: uuid.UUID,
        limit: int = DEFAULT_LIMIT,
        cursor: str | None = None,
    ) -> MessagePage:
        """Return one newest-first page of ``thread_id``'s history.

        THREAD-ISOLATED: the only predicate on identity is ``thread_id`` — a
        page for one thread can never surface another thread's rows. ``limit``
        is clamped to ``[1, MAX_LIMIT]``. When ``cursor`` is supplied, only rows
        strictly older than the encoded ``(created_at, id)`` position are
        returned (keyset pagination — no OFFSET, no gaps/dupes at boundaries).
        """
        limit = max(1, min(limit, MAX_LIMIT))
        stmt = select(MagiMessage).where(MagiMessage.thread_id == thread_id)
        if cursor is not None:
            last_created_at, last_id = _decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    MagiMessage.created_at < last_created_at,
                    and_(
                        MagiMessage.created_at == last_created_at,
                        MagiMessage.id < last_id,
                    ),
                )
            )
        # Fetch limit+1 to detect whether a further page exists without a count.
        stmt = stmt.order_by(
            MagiMessage.created_at.desc(), MagiMessage.id.desc()
        ).limit(limit + 1)
        rows = list((await self._session.execute(stmt)).scalars().all())

        next_cursor: str | None = None
        if len(rows) > limit:
            rows = rows[:limit]
            last = rows[-1]
            next_cursor = _encode_cursor(last.created_at, last.id)
        return MessagePage(messages=rows, next_cursor=next_cursor)
