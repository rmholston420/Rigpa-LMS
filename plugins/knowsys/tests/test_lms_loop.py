"""Slice 2.12 — Knowsys LMS-loop event-handler acceptance tests.

Three required tests per Phase 02 spec §2.12 (line 555-557):

* ``test_apex_intention_updated_creates_insight_note`` — publishing
  ``apex.intention.updated`` with ``source_trigger="magi_reply"`` on the
  shared in-process ``EventBus`` inserts one ``Note`` row in
  ``00-inbox/`` with ``type='insight'`` and ``external_ref`` linking it
  back to the intention.
* ``test_idempotent_on_duplicate_event`` — publishing the same event
  twice leaves exactly one note row (dedup on
  ``notes.external_ref = intention_id``).
* ``test_knowsys_note_created_event_published`` — the handler emits
  ``knowsys.note.created`` with a payload carrying the new
  ``note_id`` / ``external_ref``.

Plus one supplementary case:

* ``test_handler_ignores_non_magi_reply_trigger`` — an
  ``apex.intention.updated`` with a non-``magi_reply`` trigger is
  dropped silently (no note, no emission).

* ``test_knowsys_plugin_satisfies_has_event_handlers_protocol`` — the
  ``KnowsysPlugin`` conforms to the ``HasEventHandlers`` runtime-
  checkable Protocol (ADR-009 / core plugin registry contract).

The SQLite in-memory fixture pattern mirrors ``test_mcp_server.py``:
Vector/TSVECTOR/Computed shims + ``now()`` / ``gen_random_uuid()``
SQLite functions keep the tests hermetic (no Postgres required).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import pytest
import pytest_asyncio
from fastapi import FastAPI
from pgvector.sqlalchemy import Vector
from rigpa.core.events import get_event_bus
from rigpa.core.plugins import HasEventHandlers
from rigpa.db.base import Base
from rigpa_knowsys.db import register_models
from rigpa_knowsys.event_handlers import (
    APEX_INTENTION_UPDATED_TOPIC,
    INBOX_FOLDER,
    INSIGHT_NOTE_TYPE,
    MAGI_REPLY_TRIGGER,
    build_apex_intention_updated_handler,
    build_event_handlers,
)
from rigpa_knowsys.models import Note
from rigpa_knowsys.plugin import KnowsysPlugin
from rigpa_knowsys.services.events import NOTE_CREATED_TOPIC
from sqlalchemy import event, func, select
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


# =========================================================================
# SQLite compatibility shims (mirrors test_mcp_server / test_para_seed)
# =========================================================================


@compiles(TSVECTOR, "sqlite")  # type: ignore[misc]
def _compile_tsvector_sqlite(_type: TSVECTOR, _compiler: object, **_kw: object) -> str:
    return "TEXT"


@compiles(Vector, "sqlite")  # type: ignore[misc]
def _compile_vector_sqlite(_type: Vector, _compiler: object, **_kw: object) -> str:
    return "BLOB"


@compiles(CreateColumn, "sqlite")  # type: ignore[misc]
def _compile_create_column_sqlite(
    element: CreateColumn, compiler: object, **kw: object
) -> str:
    column = element.element
    if column.computed is not None:
        # Strip the Postgres-only ``Computed(...)`` clause on SQLite.
        computed = column.computed
        column.computed = None
        try:
            return compiler.visit_create_column(element, **kw)  # type: ignore[attr-defined]
        finally:
            column.computed = computed
    return compiler.visit_create_column(element, **kw)  # type: ignore[attr-defined]


TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


def _install_sqlite_functions(dbapi_conn: object, _record: object) -> None:
    """Register the Postgres builtins the Note DDL / defaults expect."""
    import datetime as _dt
    import uuid as _uuid

    dbapi_conn.create_function("now", 0, lambda: _dt.datetime.now(_dt.UTC).isoformat())  # type: ignore[attr-defined]
    dbapi_conn.create_function("gen_random_uuid", 0, lambda: str(_uuid.uuid4()))  # type: ignore[attr-defined]


# =========================================================================
# Fixtures
# =========================================================================


@pytest_asyncio.fixture
async def test_engine():
    """Fresh in-memory SQLite engine per test with Knowsys tables built."""
    register_models()
    engine = create_async_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(engine.sync_engine, "connect", _install_sqlite_functions)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    event.remove(engine.sync_engine, "connect", _install_sqlite_functions)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session_factory(test_engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(test_engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def wired_plugin(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[KnowsysPlugin]:
    """Return a ``KnowsysPlugin`` post-``startup`` with the LMS loop wired.

    The plugin's ``_session_factory`` is set to the in-memory sessionmaker
    **before** ``startup`` so the handler writes to the SQLite database
    instead of trying to construct a real Postgres engine.
    """
    plugin = KnowsysPlugin()
    plugin._session_factory = db_session_factory  # type: ignore[assignment]
    app = FastAPI()
    await plugin.startup(app)
    yield plugin
    await plugin.shutdown()


def _intention_payload(
    *,
    intention_id: str | None = None,
    source_trigger: str = MAGI_REPLY_TRIGGER,
    label: str = "Increase daily meditation streak",
    current_state: str = "active",
) -> dict[str, Any]:
    """Build an ``apex.intention.updated`` payload matching the ADR-045 shape."""
    return {
        "intention_id": intention_id or str(uuid.uuid4()),
        "source_trigger": source_trigger,
        "label": label,
        "current_state": current_state,
    }


# =========================================================================
# Required acceptance tests (§2.12)
# =========================================================================


@pytest.mark.asyncio
async def test_apex_intention_updated_creates_insight_note(
    wired_plugin: KnowsysPlugin,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """A ``magi_reply``-triggered event inserts a Note in ``00-inbox/``."""
    payload = _intention_payload()
    intention_id = payload["intention_id"]

    await get_event_bus().publish(APEX_INTENTION_UPDATED_TOPIC, payload)

    async with db_session_factory() as session:
        stmt = select(Note).where(Note.external_ref == intention_id)
        row = (await session.execute(stmt)).scalar_one()

    assert row.type == INSIGHT_NOTE_TYPE
    assert row.para_folder == INBOX_FOLDER
    assert row.title == payload["label"]
    assert row.body == f"Intention update: {payload['current_state']}"
    assert row.external_ref == intention_id
    assert row.deleted_at is None


@pytest.mark.asyncio
async def test_idempotent_on_duplicate_event(
    wired_plugin: KnowsysPlugin,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Publishing the same event twice leaves exactly one row."""
    payload = _intention_payload()
    intention_id = payload["intention_id"]

    bus = get_event_bus()
    await bus.publish(APEX_INTENTION_UPDATED_TOPIC, payload)
    await bus.publish(APEX_INTENTION_UPDATED_TOPIC, payload)

    async with db_session_factory() as session:
        count_stmt = (
            select(func.count())
            .select_from(Note)
            .where(Note.external_ref == intention_id)
        )
        row_count = (await session.execute(count_stmt)).scalar_one()

    assert row_count == 1, (
        f"idempotency violated: {row_count} rows written for intention {intention_id}"
    )


@pytest.mark.asyncio
async def test_knowsys_note_created_event_published(
    wired_plugin: KnowsysPlugin,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """The handler emits ``knowsys.note.created`` with the new note_id."""
    captured: list[tuple[str, Any]] = []

    async def _capture(event_type: str, evt_payload: Any) -> None:  # noqa: ANN401
        captured.append((event_type, evt_payload))

    bus = get_event_bus()
    bus.subscribe(NOTE_CREATED_TOPIC, _capture)

    payload = _intention_payload()
    intention_id = payload["intention_id"]
    await bus.publish(APEX_INTENTION_UPDATED_TOPIC, payload)

    assert len(captured) == 1, f"expected 1 emission, got {len(captured)}: {captured}"
    topic, emitted = captured[0]
    assert topic == NOTE_CREATED_TOPIC
    assert emitted["external_ref"] == intention_id
    assert emitted["note_type"] == INSIGHT_NOTE_TYPE
    assert emitted["para_folder"] == INBOX_FOLDER
    assert emitted["source_topic"] == APEX_INTENTION_UPDATED_TOPIC

    # Cross-check that emitted note_id matches the DB row.
    async with db_session_factory() as session:
        row = (
            await session.execute(select(Note).where(Note.external_ref == intention_id))
        ).scalar_one()
    assert str(emitted["note_id"]) == str(row.id)


# =========================================================================
# Supplementary tests
# =========================================================================


@pytest.mark.asyncio
async def test_handler_ignores_non_magi_reply_trigger(
    wired_plugin: KnowsysPlugin,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Events with a non-``magi_reply`` trigger are silently dropped."""
    captured: list[tuple[str, Any]] = []

    async def _capture(event_type: str, evt_payload: Any) -> None:  # noqa: ANN401
        captured.append((event_type, evt_payload))

    bus = get_event_bus()
    bus.subscribe(NOTE_CREATED_TOPIC, _capture)

    payload = _intention_payload(source_trigger="user_edit")
    intention_id = payload["intention_id"]
    await bus.publish(APEX_INTENTION_UPDATED_TOPIC, payload)

    async with db_session_factory() as session:
        count_stmt = (
            select(func.count())
            .select_from(Note)
            .where(Note.external_ref == intention_id)
        )
        row_count = (await session.execute(count_stmt)).scalar_one()

    assert row_count == 0
    assert captured == []


@pytest.mark.asyncio
async def test_handler_ignores_malformed_payload(
    wired_plugin: KnowsysPlugin,
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Missing ``intention_id`` produces no row and no emission."""
    captured: list[tuple[str, Any]] = []

    async def _capture(event_type: str, evt_payload: Any) -> None:  # noqa: ANN401
        captured.append((event_type, evt_payload))

    bus = get_event_bus()
    bus.subscribe(NOTE_CREATED_TOPIC, _capture)

    # Missing intention_id — handler must return early without touching DB.
    await bus.publish(
        APEX_INTENTION_UPDATED_TOPIC,
        {"source_trigger": MAGI_REPLY_TRIGGER, "label": "x", "current_state": "y"},
    )

    async with db_session_factory() as session:
        row_count = (
            await session.execute(select(func.count()).select_from(Note))
        ).scalar_one()

    assert row_count == 0
    assert captured == []


# =========================================================================
# Protocol conformance / plumbing
# =========================================================================


def test_knowsys_plugin_satisfies_has_event_handlers_protocol() -> None:
    """``KnowsysPlugin`` conforms to the ``HasEventHandlers`` Protocol."""
    plugin = KnowsysPlugin()
    plugin._session_factory = lambda: None  # type: ignore[assignment,return-value]
    assert isinstance(plugin, HasEventHandlers)


@pytest.mark.asyncio
async def test_build_event_handlers_returns_mapping(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """``build_event_handlers`` returns the expected topic mapping."""
    handlers = build_event_handlers(db_session_factory)
    assert set(handlers.keys()) == {APEX_INTENTION_UPDATED_TOPIC}
    # The value is an async callable (str, Any) -> None.
    handler = handlers[APEX_INTENTION_UPDATED_TOPIC]
    assert callable(handler)


@pytest.mark.asyncio
async def test_handler_ignores_wrong_topic(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Directly invoking the handler with a wrong topic no-ops safely."""
    handler = build_apex_intention_updated_handler(db_session_factory)
    # Should not raise and should not create any rows.
    await handler("some.other.topic", _intention_payload())

    async with db_session_factory() as session:
        row_count = (
            await session.execute(select(func.count()).select_from(Note))
        ).scalar_one()
    assert row_count == 0


@pytest.mark.asyncio
async def test_shutdown_unsubscribes_handler(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """After ``shutdown``, a second publish does not create a note."""
    plugin = KnowsysPlugin()
    plugin._session_factory = db_session_factory  # type: ignore[assignment]
    app = FastAPI()
    await plugin.startup(app)
    await plugin.shutdown()

    payload = _intention_payload()
    await get_event_bus().publish(APEX_INTENTION_UPDATED_TOPIC, payload)

    async with db_session_factory() as session:
        row_count = (
            await session.execute(select(func.count()).select_from(Note))
        ).scalar_one()
    assert row_count == 0


# =========================================================================
# Direct-call fallback title/body coverage
# =========================================================================


@pytest.mark.asyncio
async def test_handler_uses_fallback_title_when_label_missing(
    db_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Missing ``label`` falls back to a deterministic ``Intention {id}``."""
    handler = build_apex_intention_updated_handler(db_session_factory)
    intention_id = str(uuid.uuid4())
    await handler(
        APEX_INTENTION_UPDATED_TOPIC,
        {
            "intention_id": intention_id,
            "source_trigger": MAGI_REPLY_TRIGGER,
            "current_state": "revised",
        },
    )
    async with db_session_factory() as session:
        row = (
            await session.execute(select(Note).where(Note.external_ref == intention_id))
        ).scalar_one()
    assert row.title == f"Intention {intention_id}"
    assert row.body == "Intention update: revised"
    # Sanity: created_at populated with a tz-aware UTC datetime.
    assert isinstance(row.created_at, datetime)
    assert row.created_at.tzinfo is not None or row.created_at <= datetime.now(UTC).replace(tzinfo=None)  # noqa: DTZ005
