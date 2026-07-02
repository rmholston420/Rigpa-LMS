"""``MagiCognitiveAxisProvider`` — read-only cognitive-axis projection (Slice 5.10).

Projects the Slice 5.9 persistence tables (``magi_threads`` / ``magi_messages``
/ ``magi_councils``) into the ``cognitive`` axis payload of a
:class:`~rigpa.protocols.twin_state.TwinStateSnapshot`. This is Option A of the
D11/Q3 reconciliation: a pure projection. There is NO provider Protocol, NO
provider registry, and NO write path — the kernel ``TwinStateSnapshot`` model
and the ``apps/vlifeos`` assembler are untouched.

Every read is scoped to the target ``principal_id``:

* ``recent_decisions`` joins ``magi_councils`` → ``magi_threads`` so a council's
  decision is only ever surfaced to the principal that owns its thread.
* ``attention_proxy`` counts only the principal's own active (most-recently
  updated, non-archived) thread, so another principal's or thread's traffic can
  never inflate it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select

from rigpa_magi.models import MagiCouncil, MagiMessage, MagiThread
from rigpa_magi.settings import MagiSettings

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["CognitiveAxisData", "MagiCognitiveAxisProvider"]

#: Hard character cap applied to each recent-decision string (unicode-safe).
_DECISION_MAX_CHARS = 140
#: Number of most-recent decisions surfaced on the axis.
_RECENT_DECISIONS_LIMIT = 5
#: Rolling window over which recent messages count toward the attention proxy.
_ATTENTION_WINDOW = timedelta(minutes=30)


@dataclass(frozen=True, slots=True)
class CognitiveAxisData:
    """Typed cognitive-axis projection result.

    Exposes attribute access (``data.attention_proxy``) for callers/tests while
    :meth:`to_axis_dict` renders the plain-dict payload the D11 reconciliation
    requires be dropped into ``TwinStateSnapshot.cognitive``.
    """

    recent_decisions: list[str] = field(default_factory=list)
    attention_proxy: float = 0.0

    def to_axis_dict(self) -> dict[str, Any]:
        """Render the axis payload — ONLY the two projection keys, nothing else."""
        return {
            "recent_decisions": list(self.recent_decisions),
            "attention_proxy": self.attention_proxy,
        }


class MagiCognitiveAxisProvider:
    """Read-only projection of Magi persistence into the cognitive axis.

    Mirrors the Slice 5.9 services: constructed with an ``AsyncSession`` and
    performs NO writes. ``session`` may be ``None`` for the offline paths
    (:meth:`__test_instance__` / :meth:`snapshot_empty`) that never touch the DB.
    """

    def __init__(self, session: AsyncSession | None) -> None:
        self._session = session

    @property
    def _db(self) -> AsyncSession:
        """The live session, or raise if this instance is DB-less (offline)."""
        if self._session is None:
            raise RuntimeError(
                "MagiCognitiveAxisProvider has no session; snapshot() requires a "
                "live AsyncSession (use snapshot_empty() for the offline path)."
            )
        return self._session

    @classmethod
    def __test_instance__(cls) -> MagiCognitiveAxisProvider:
        """Build an instance WITHOUT a live DB for the spec smoke test."""
        return cls(session=None)

    async def snapshot_empty(self) -> CognitiveAxisData:
        """Return the empty projection without issuing any query."""
        return CognitiveAxisData(recent_decisions=[], attention_proxy=0.0)

    async def snapshot(self, principal_id: UUID) -> CognitiveAxisData:
        """Project the principal's cognitive axis from the 5.9 tables."""
        recent_decisions = await self._recent_decisions(principal_id)
        attention_proxy = await self._attention_proxy(principal_id)
        return CognitiveAxisData(
            recent_decisions=recent_decisions,
            attention_proxy=attention_proxy,
        )

    async def _recent_decisions(self, principal_id: UUID) -> list[str]:
        """Newest-first resolved-content of the principal's last councils.

        Scoped by joining councils to their owning thread — a council is only
        ever surfaced to the principal that owns its thread.
        """
        stmt = (
            select(MagiCouncil.resolved_content)
            .join(MagiThread, MagiCouncil.thread_id == MagiThread.id)
            .where(MagiThread.principal_id == principal_id)
            .order_by(MagiCouncil.created_at.desc())
            .limit(_RECENT_DECISIONS_LIMIT)
        )
        rows = (await self._db.execute(stmt)).scalars().all()
        return [content[:_DECISION_MAX_CHARS] for content in rows]

    async def _attention_proxy(self, principal_id: UUID) -> float:
        """Normalised recent-message rate on the principal's active thread.

        ``proxy = min(count / max_per_30m, 1.0)``. Returns ``0.0`` when the cap
        is non-positive, when there is no active thread, or when no message
        landed inside the 30-minute window.
        """
        max_per_30m = MagiSettings().attention_proxy_max_messages_per_30m
        if max_per_30m <= 0:
            return 0.0

        active_thread_id = await self._active_thread_id(principal_id)
        if active_thread_id is None:
            return 0.0

        window_start = datetime.now(UTC) - _ATTENTION_WINDOW
        count_stmt = (
            select(func.count())
            .select_from(MagiMessage)
            .where(
                MagiMessage.thread_id == active_thread_id,
                MagiMessage.created_at >= window_start,
            )
        )
        count = (await self._db.execute(count_stmt)).scalar_one()
        return min(count / max_per_30m, 1.0)

    async def _active_thread_id(self, principal_id: UUID) -> UUID | None:
        """Return the principal's most-recently-updated non-archived thread id."""
        stmt = (
            select(MagiThread.id)
            .where(
                MagiThread.principal_id == principal_id,
                MagiThread.archived_at.is_(None),
            )
            .order_by(MagiThread.updated_at.desc())
            .limit(1)
        )
        return (await self._db.execute(stmt)).scalar_one_or_none()
