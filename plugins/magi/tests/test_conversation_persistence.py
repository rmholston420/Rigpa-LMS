"""Slice 5.9 — conversation persistence acceptance tests.

Reuses the plugin-standard in-memory SQLite harness (mirrors
``knowsys/tests/test_lms_loop.py``): a fresh engine per test, ``create_all`` over
the shared ``rigpa.db.base.Base`` metadata, plus SQLite shims for the Postgres
types/functions the ``magi_*`` DDL and defaults expect (``gen_random_uuid()``,
``now()``, ``JSONB``).

Coverage:

1. Round-trip: thread → user message → council + replies → assistant message;
   ``get_history`` returns the ordered sequence with ``evidence_refs`` /
   ``tone_directive`` intact.
2. Cross-thread isolation (load-bearing): history for thread B never surfaces a
   row from thread A.
3. Pagination: >50 messages paginate via cursor with no dupes/gaps at the page
   boundary; the limit clamp is respected.
4. Cascade: deleting a thread reaps its messages; deleting a council reaps its
   replies.
5. Migration cycle: model metadata ``create_all`` / ``drop_all`` round-trips
   cleanly for every ``magi_*`` table.
6. Principal scoping: ``get_thread`` for the wrong principal returns ``None``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from rigpa.db.base import Base
from rigpa.db.registry import register_models
from rigpa_magi.models import (
    MagiCouncil,
    MagiCouncillorReply,
    MagiMessage,
    MagiThread,
)
from rigpa_magi.services import CouncilService, MessageService, ThreadService
from sqlalchemy import delete, event, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


# =========================================================================
# SQLite compatibility shims
# =========================================================================


@compiles(JSONB, "sqlite")  # type: ignore[misc]
def _compile_jsonb_sqlite(_type: JSONB, _compiler: object, **_kw: object) -> str:
    return "JSON"


TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


def _install_sqlite_functions(dbapi_conn: object, _record: object) -> None:
    """Register the Postgres builtins the magi DDL / defaults expect."""
    import datetime as _dt
    import uuid as _uuid

    dbapi_conn.create_function("now", 0, lambda: _dt.datetime.now(_dt.UTC).isoformat())  # type: ignore[attr-defined]
    dbapi_conn.create_function("gen_random_uuid", 0, lambda: str(_uuid.uuid4()))  # type: ignore[attr-defined]


# =========================================================================
# Fixtures
# =========================================================================


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[object]:
    """Fresh in-memory SQLite engine per test with every table built."""
    register_models()
    eng = create_async_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(eng.sync_engine, "connect", _install_sqlite_functions)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    event.remove(eng.sync_engine, "connect", _install_sqlite_functions)
    await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine: object) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


# =========================================================================
# 1. Round-trip
# =========================================================================


@pytest.mark.asyncio
async def test_round_trip_history_preserves_payloads(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    async with session_factory() as session:
        threads = ThreadService(session)
        messages = MessageService(session)
        councils = CouncilService(session)

        thread = await threads.create_thread(principal, title="t")
        user_msg = await messages.append_message(
            thread.id,
            role="user",
            content="what is dao?",
            evidence_refs=["gnosis-1"],
            tone_directive={"meditation_state": "calm", "pacing_modifier": 0.5},
        )
        council = await councils.record_council(
            thread_id=thread.id,
            message_id=user_msg.id,
            strategy_requested="MAJORITY",
            strategy_used="MAJORITY",
            resolved_content="the way",
            dissent_summary=None,
        )
        await councils.record_councillor_reply(
            council.id, "caspar", "gpt-x", "reply-a", confidence=1.0, latency_ms=12
        )
        await councils.record_councillor_reply(
            council.id, "melchior", "gpt-y", "reply-b", confidence=0.8, latency_ms=20
        )
        await messages.append_message(
            thread.id,
            role="assistant",
            content="the way",
            evidence_refs=["gnosis-1"],
            tone_directive={"meditation_state": "calm", "pacing_modifier": 0.5},
        )
        await session.commit()

    async with session_factory() as session:
        page = await MessageService(session).get_history(thread.id)
        roles = [m.role for m in page.messages]
        # Newest-first: assistant then user.
        assert roles == ["assistant", "user"]
        assert page.next_cursor is None
        user_row = page.messages[1]
        assert user_row.evidence_refs == ["gnosis-1"]
        assert user_row.tone_directive == {"meditation_state": "calm", "pacing_modifier": 0.5}

        reply_count = await session.scalar(
            select(func.count()).select_from(MagiCouncillorReply).where(
                MagiCouncillorReply.council_id == council.id
            )
        )
        assert reply_count == 2


# =========================================================================
# 2. Cross-thread isolation (load-bearing)
# =========================================================================


@pytest.mark.asyncio
async def test_history_is_thread_isolated(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    async with session_factory() as session:
        threads = ThreadService(session)
        messages = MessageService(session)
        thread_a = await threads.create_thread(principal, title="A")
        thread_b = await threads.create_thread(principal, title="B")
        await messages.append_message(thread_a.id, role="user", content="A-only-1")
        await messages.append_message(thread_a.id, role="assistant", content="A-only-2")
        await messages.append_message(thread_b.id, role="user", content="B-only-1")
        await session.commit()

    async with session_factory() as session:
        page_b = await MessageService(session).get_history(thread_b.id)
        contents = {m.content for m in page_b.messages}
        assert contents == {"B-only-1"}
        assert all(m.thread_id == thread_b.id for m in page_b.messages)


# =========================================================================
# 3. Pagination
# =========================================================================


@pytest.mark.asyncio
async def test_cursor_pagination_no_dupes_or_gaps(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    total = 55
    base = datetime(2026, 1, 1, tzinfo=UTC)
    async with session_factory() as session:
        thread = await ThreadService(session).create_thread(principal)
        # Explicit, strictly increasing timestamps so ordering is deterministic.
        for i in range(total):
            session.add(
                MagiMessage(
                    thread_id=thread.id,
                    role="user",
                    content=f"m{i:03d}",
                    created_at=base + timedelta(seconds=i),
                )
            )
        await session.commit()

    seen: list[str] = []
    cursor: str | None = None
    async with session_factory() as session:
        service = MessageService(session)
        pages = 0
        while True:
            page = await service.get_history(thread.id, limit=20, cursor=cursor)
            assert len(page.messages) <= 20  # limit respected
            seen.extend(m.content for m in page.messages)
            pages += 1
            if page.next_cursor is None:
                break
            cursor = page.next_cursor
            assert pages < 10  # guard against an infinite loop

    # No dupes, no gaps: every message seen exactly once.
    assert len(seen) == total
    assert len(set(seen)) == total
    # Newest-first, contiguous, descending.
    assert seen == [f"m{i:03d}" for i in range(total - 1, -1, -1)]


@pytest.mark.asyncio
async def test_limit_is_clamped(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    async with session_factory() as session:
        thread = await ThreadService(session).create_thread(principal)
        for i in range(5):
            await MessageService(session).append_message(
                thread.id, role="user", content=f"c{i}"
            )
        await session.commit()

    async with session_factory() as session:
        # Over-max clamps to MAX_LIMIT (200) — still returns all 5.
        page = await MessageService(session).get_history(thread.id, limit=99999)
        assert len(page.messages) == 5


# =========================================================================
# 4. Cascade
# =========================================================================


@pytest.mark.asyncio
async def test_thread_delete_cascades_messages(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    async with session_factory() as session:
        thread = await ThreadService(session).create_thread(principal)
        await MessageService(session).append_message(
            thread.id, role="user", content="x"
        )
        await session.commit()
        thread_id = thread.id

    async with session_factory() as session:
        # PRAGMA foreign_keys must be on for SQLite cascade; enable per-conn.
        await session.execute(select(func.count()).select_from(MagiMessage))
        await _enable_sqlite_fks(session)
        await session.execute(delete(MagiThread).where(MagiThread.id == thread_id))
        await session.commit()

    async with session_factory() as session:
        remaining = await session.scalar(
            select(func.count()).select_from(MagiMessage).where(
                MagiMessage.thread_id == thread_id
            )
        )
        assert remaining == 0


@pytest.mark.asyncio
async def test_council_delete_cascades_replies(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    async with session_factory() as session:
        threads = ThreadService(session)
        messages = MessageService(session)
        councils = CouncilService(session)
        thread = await threads.create_thread(principal)
        msg = await messages.append_message(thread.id, role="user", content="q")
        council = await councils.record_council(
            thread_id=thread.id,
            message_id=msg.id,
            strategy_requested="MAJORITY",
            strategy_used="MAJORITY",
            resolved_content="a",
        )
        await councils.record_councillor_reply(
            council.id, "caspar", "gpt-x", "r"
        )
        await session.commit()
        council_id = council.id

    async with session_factory() as session:
        await _enable_sqlite_fks(session)
        await session.execute(delete(MagiCouncil).where(MagiCouncil.id == council_id))
        await session.commit()

    async with session_factory() as session:
        remaining = await session.scalar(
            select(func.count()).select_from(MagiCouncillorReply).where(
                MagiCouncillorReply.council_id == council_id
            )
        )
        assert remaining == 0


async def _enable_sqlite_fks(session: AsyncSession) -> None:
    """Turn on SQLite FK enforcement for the current connection."""
    from sqlalchemy import text

    await session.execute(text("PRAGMA foreign_keys=ON"))


# =========================================================================
# 5. Migration cycle (metadata create_all / drop_all)
# =========================================================================


@pytest.mark.asyncio
async def test_metadata_create_drop_cycle_is_clean() -> None:
    register_models()
    eng = create_async_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(eng.sync_engine, "connect", _install_sqlite_functions)
    magi_tables = {
        "magi_threads",
        "magi_messages",
        "magi_councils",
        "magi_councillor_replies",
        "magi_policy_cache",
    }
    try:
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        def _tables(sync_conn: object) -> set[str]:
            from sqlalchemy import inspect

            return set(inspect(sync_conn).get_table_names())

        async with eng.connect() as conn:
            after_create = await conn.run_sync(_tables)
        assert magi_tables <= after_create

        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        async with eng.connect() as conn:
            after_drop = await conn.run_sync(_tables)
        assert magi_tables.isdisjoint(after_drop)

        # Re-create: idempotent up→down→up.
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with eng.connect() as conn:
            after_recreate = await conn.run_sync(_tables)
        assert magi_tables <= after_recreate
    finally:
        event.remove(eng.sync_engine, "connect", _install_sqlite_functions)
        await eng.dispose()


# =========================================================================
# 6. Principal scoping
# =========================================================================


@pytest.mark.asyncio
async def test_get_thread_rejects_wrong_principal(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    owner = uuid.uuid4()
    intruder = uuid.uuid4()
    async with session_factory() as session:
        threads = ThreadService(session)
        thread = await threads.create_thread(owner, title="private")
        await session.commit()
        thread_id = thread.id

    async with session_factory() as session:
        threads = ThreadService(session)
        assert await threads.get_thread(thread_id, owner) is not None
        assert await threads.get_thread(thread_id, intruder) is None
