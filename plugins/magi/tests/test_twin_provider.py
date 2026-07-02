"""Slice 5.10 — cognitive-axis projection tests.

Reuses the Slice 5.9 in-memory SQLite harness (fresh engine per test,
``create_all`` over ``rigpa.db.base.Base`` metadata, plus the Postgres builtin
shims: ``gen_random_uuid()`` / ``now()`` / ``JSONB``→``JSON``). Covers the
:class:`~rigpa_magi.twin_provider.MagiCognitiveAxisProvider` projection:
recent-decisions (limit 5, newest-first, 140-char truncation, principal-scoped
join), attention-proxy normalisation (30-min window, active-thread selection,
clamp), principal isolation, and the offline empty-state / smoke contracts.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from rigpa.db.base import Base
from rigpa.db.registry import register_models
from rigpa_magi.models import MagiCouncil, MagiMessage, MagiThread
from rigpa_magi.twin_provider import CognitiveAxisData, MagiCognitiveAxisProvider
from sqlalchemy import event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


# =========================================================================
# SQLite compatibility shims (mirrors test_conversation_persistence.py)
# =========================================================================


@compiles(JSONB, "sqlite")  # type: ignore[misc]
def _compile_jsonb_sqlite(_type: JSONB, _compiler: object, **_kw: object) -> str:
    return "JSON"


TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


def _install_sqlite_functions(dbapi_conn: object, _record: object) -> None:
    import datetime as _dt
    import uuid as _uuid

    dbapi_conn.create_function("now", 0, lambda: _dt.datetime.now(_dt.UTC).isoformat())  # type: ignore[attr-defined]
    dbapi_conn.create_function("gen_random_uuid", 0, lambda: str(_uuid.uuid4()))  # type: ignore[attr-defined]


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[object]:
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
# Test data helpers
# =========================================================================


async def _make_thread(
    session: AsyncSession,
    principal_id: uuid.UUID,
    *,
    updated_at: datetime | None = None,
    archived_at: datetime | None = None,
) -> MagiThread:
    thread = MagiThread(principal_id=principal_id, archived_at=archived_at)
    if updated_at is not None:
        thread.updated_at = updated_at
    session.add(thread)
    await session.flush()
    return thread


async def _add_message(
    session: AsyncSession,
    thread_id: uuid.UUID,
    *,
    created_at: datetime,
    content: str = "m",
) -> MagiMessage:
    msg = MagiMessage(
        thread_id=thread_id, role="user", content=content, created_at=created_at
    )
    session.add(msg)
    await session.flush()
    return msg


async def _add_council(
    session: AsyncSession,
    thread_id: uuid.UUID,
    message_id: uuid.UUID,
    *,
    resolved_content: str,
    created_at: datetime,
) -> MagiCouncil:
    council = MagiCouncil(
        thread_id=thread_id,
        message_id=message_id,
        strategy_requested="MAJORITY",
        strategy_used="MAJORITY",
        resolved_content=resolved_content,
        created_at=created_at,
    )
    session.add(council)
    await session.flush()
    return council


# =========================================================================
# 1. Empty state
# =========================================================================


@pytest.mark.asyncio
async def test_snapshot_empty_returns_zero_state(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        provider = MagiCognitiveAxisProvider(session)
        data = await provider.snapshot_empty()
    assert data.attention_proxy == 0.0
    assert data.recent_decisions == []


@pytest.mark.asyncio
async def test_snapshot_for_principal_with_no_data(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        data = await MagiCognitiveAxisProvider(session).snapshot(uuid.uuid4())
    assert data.attention_proxy == 0.0
    assert data.recent_decisions == []


# =========================================================================
# 2. recent_decisions — limit, ordering, truncation
# =========================================================================


@pytest.mark.asyncio
async def test_recent_decisions_returns_five_newest_first(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    base = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)
    async with session_factory() as session:
        thread = await _make_thread(session, principal)
        for i in range(6):
            msg = await _add_message(session, thread.id, created_at=base)
            await _add_council(
                session,
                thread.id,
                msg.id,
                resolved_content=f"decision-{i}",
                created_at=base + timedelta(minutes=i),
            )
        await session.commit()

    async with session_factory() as session:
        data = await MagiCognitiveAxisProvider(session).snapshot(principal)

    assert len(data.recent_decisions) == 5
    # Newest-first: decision-5 (latest created_at) down through decision-1.
    assert data.recent_decisions == [f"decision-{i}" for i in range(5, 0, -1)]


@pytest.mark.asyncio
async def test_recent_decisions_truncates_to_140_chars(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    base = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)
    long_content = "x" * 300
    short_content = "brief"
    async with session_factory() as session:
        thread = await _make_thread(session, principal)
        msg_long = await _add_message(session, thread.id, created_at=base)
        await _add_council(
            session,
            thread.id,
            msg_long.id,
            resolved_content=long_content,
            created_at=base + timedelta(minutes=1),
        )
        msg_short = await _add_message(session, thread.id, created_at=base)
        await _add_council(
            session,
            thread.id,
            msg_short.id,
            resolved_content=short_content,
            created_at=base,
        )
        await session.commit()

    async with session_factory() as session:
        data = await MagiCognitiveAxisProvider(session).snapshot(principal)

    # Newest (long) first, then the short one unchanged.
    assert len(data.recent_decisions[0]) == 140
    assert data.recent_decisions[0] == "x" * 140
    assert data.recent_decisions[1] == short_content


# =========================================================================
# 3. attention_proxy — normalisation, window, active-thread selection
# =========================================================================


@pytest.mark.asyncio
async def test_attention_proxy_zero_with_no_messages(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    async with session_factory() as session:
        await _make_thread(session, principal)
        await session.commit()

    async with session_factory() as session:
        data = await MagiCognitiveAxisProvider(session).snapshot(principal)
    assert data.attention_proxy == 0.0


@pytest.mark.asyncio
async def test_attention_proxy_below_max_is_ratio(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    now = datetime.now(UTC)
    async with session_factory() as session:
        thread = await _make_thread(session, principal, updated_at=now)
        for _ in range(5):
            await _add_message(
                session, thread.id, created_at=now - timedelta(minutes=1)
            )
        await session.commit()

    async with session_factory() as session:
        data = await MagiCognitiveAxisProvider(session).snapshot(principal)
    # 5 messages, default cap 20 → 0.25.
    assert data.attention_proxy == pytest.approx(0.25)


@pytest.mark.asyncio
async def test_attention_proxy_at_and_above_max_clamps_to_one(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime.now(UTC)

    # count == max → exactly 1.0
    principal_eq = uuid.uuid4()
    async with session_factory() as session:
        thread = await _make_thread(session, principal_eq, updated_at=now)
        for _ in range(20):
            await _add_message(
                session, thread.id, created_at=now - timedelta(minutes=1)
            )
        await session.commit()
    async with session_factory() as session:
        data_eq = await MagiCognitiveAxisProvider(session).snapshot(principal_eq)
    assert data_eq.attention_proxy == 1.0

    # count > max → clamped to 1.0
    principal_over = uuid.uuid4()
    async with session_factory() as session:
        thread = await _make_thread(session, principal_over, updated_at=now)
        for _ in range(35):
            await _add_message(
                session, thread.id, created_at=now - timedelta(minutes=1)
            )
        await session.commit()
    async with session_factory() as session:
        data_over = await MagiCognitiveAxisProvider(session).snapshot(principal_over)
    assert data_over.attention_proxy == 1.0


@pytest.mark.asyncio
async def test_attention_proxy_excludes_messages_older_than_30_min(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    now = datetime.now(UTC)
    async with session_factory() as session:
        thread = await _make_thread(session, principal, updated_at=now)
        # Inside the window.
        await _add_message(session, thread.id, created_at=now - timedelta(minutes=5))
        # Outside the window (older than 30 min).
        await _add_message(session, thread.id, created_at=now - timedelta(minutes=45))
        await _add_message(session, thread.id, created_at=now - timedelta(hours=2))
        await session.commit()

    async with session_factory() as session:
        data = await MagiCognitiveAxisProvider(session).snapshot(principal)
    # Only 1 of 3 counts → 1/20 = 0.05.
    assert data.attention_proxy == pytest.approx(0.05)


@pytest.mark.asyncio
async def test_attention_proxy_excludes_other_thread_messages(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    now = datetime.now(UTC)
    async with session_factory() as session:
        active = await _make_thread(session, principal, updated_at=now)
        older = await _make_thread(
            session, principal, updated_at=now - timedelta(hours=1)
        )
        await _add_message(session, active.id, created_at=now - timedelta(minutes=1))
        # Traffic on the non-active thread must NOT inflate the proxy.
        for _ in range(10):
            await _add_message(
                session, older.id, created_at=now - timedelta(minutes=1)
            )
        await session.commit()

    async with session_factory() as session:
        data = await MagiCognitiveAxisProvider(session).snapshot(principal)
    # Only the 1 message on the active thread counts → 0.05.
    assert data.attention_proxy == pytest.approx(0.05)


@pytest.mark.asyncio
async def test_active_thread_is_most_recently_updated_non_archived(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal = uuid.uuid4()
    now = datetime.now(UTC)
    async with session_factory() as session:
        # Most-recently-updated active thread has few messages.
        newest = await _make_thread(session, principal, updated_at=now)
        # Older active thread has many messages — must be ignored.
        older = await _make_thread(
            session, principal, updated_at=now - timedelta(hours=2)
        )
        # Archived thread updated most recently — must be ignored.
        archived = await _make_thread(
            session,
            principal,
            updated_at=now + timedelta(hours=1),
            archived_at=now,
        )
        await _add_message(session, newest.id, created_at=now - timedelta(minutes=1))
        for _ in range(15):
            await _add_message(
                session, older.id, created_at=now - timedelta(minutes=1)
            )
        for _ in range(15):
            await _add_message(
                session, archived.id, created_at=now - timedelta(minutes=1)
            )
        await session.commit()

    async with session_factory() as session:
        data = await MagiCognitiveAxisProvider(session).snapshot(principal)
    # Selects `newest` (1 msg) → 1/20 = 0.05.
    assert data.attention_proxy == pytest.approx(0.05)


# =========================================================================
# 4. Principal isolation (load-bearing)
# =========================================================================


@pytest.mark.asyncio
async def test_principal_isolation_for_decisions_and_attention(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    principal_a = uuid.uuid4()
    principal_b = uuid.uuid4()
    now = datetime.now(UTC)
    base = datetime(2026, 6, 1, tzinfo=UTC)
    async with session_factory() as session:
        thread_a = await _make_thread(session, principal_a, updated_at=now)
        thread_b = await _make_thread(session, principal_b, updated_at=now)
        # A has decisions + heavy traffic.
        for i in range(3):
            msg = await _add_message(session, thread_a.id, created_at=base)
            await _add_council(
                session,
                thread_a.id,
                msg.id,
                resolved_content=f"A-decision-{i}",
                created_at=base + timedelta(minutes=i),
            )
        for _ in range(20):
            await _add_message(
                session, thread_a.id, created_at=now - timedelta(minutes=1)
            )
        # B has one decision and no recent traffic.
        msg_b = await _add_message(session, thread_b.id, created_at=base)
        await _add_council(
            session,
            thread_b.id,
            msg_b.id,
            resolved_content="B-decision",
            created_at=base,
        )
        await session.commit()

    async with session_factory() as session:
        data_b = await MagiCognitiveAxisProvider(session).snapshot(principal_b)

    assert data_b.recent_decisions == ["B-decision"]
    assert all("A-decision" not in d for d in data_b.recent_decisions)
    # A's 20 recent messages must not inflate B's proxy.
    assert data_b.attention_proxy == 0.0


# =========================================================================
# 5. Axis-dict rendering & smoke (spec §5.J)
# =========================================================================


def test_to_axis_dict_contains_only_projection_keys() -> None:
    data = CognitiveAxisData(recent_decisions=["d"], attention_proxy=0.5)
    payload = data.to_axis_dict()
    assert set(payload.keys()) == {"recent_decisions", "attention_proxy"}
    assert payload == {"recent_decisions": ["d"], "attention_proxy": 0.5}


def test_smoke_offline_empty_snapshot() -> None:
    provider = MagiCognitiveAxisProvider.__test_instance__()
    data = asyncio.run(provider.snapshot_empty())
    assert data.attention_proxy == 0.0
    assert data.recent_decisions == []
