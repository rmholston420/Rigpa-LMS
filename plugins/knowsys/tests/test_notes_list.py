"""Tests for GET /api/v1/knowsys/notes (Phase 2 Option B)."""
from __future__ import annotations

import datetime
import uuid
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pgvector.sqlalchemy import Vector
from rigpa.core.database import get_session
from rigpa.db.base import Base
from rigpa_knowsys.db import register_models
from rigpa_knowsys.models.note import Note
from rigpa_knowsys.routers.notes import router as notes_router
from sqlalchemy import event
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn

# ---------------------------------------------------------------------------
# SQLite shims (mirror test_ingest.py exactly)
# ---------------------------------------------------------------------------

@compiles(TSVECTOR, "sqlite")  # type: ignore[misc]
def _compile_tsvector_sqlite(_type: TSVECTOR, _compiler: object, **_kw: object) -> str:
    return "TEXT"


@compiles(Vector, "sqlite")  # type: ignore[misc]
def _compile_vector_sqlite(_type: Vector, _compiler: object, **_kw: object) -> str:
    return "BLOB"


@compiles(CreateColumn, "sqlite")  # type: ignore[misc]
def _compile_create_column_sqlite(element: CreateColumn, compiler: object, **kw: object) -> str:
    column = element.element
    if column.computed is not None:
        computed = column.computed
        column.computed = None
        try:
            return compiler.visit_create_column(element, **kw)  # type: ignore[attr-defined]
        finally:
            column.computed = computed
    return compiler.visit_create_column(element, **kw)  # type: ignore[attr-defined]


TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


def _install_sqlite_functions(dbapi_conn: object, _record: object) -> None:
    import datetime as _dt
    import uuid as _uuid
    dbapi_conn.create_function("now", 0, lambda: _dt.datetime.now(_dt.UTC).isoformat())  # type: ignore[attr-defined]
    dbapi_conn.create_function("gen_random_uuid", 0, lambda: str(_uuid.uuid4()))  # type: ignore[attr-defined]


@pytest_asyncio.fixture
async def test_engine():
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
async def client(test_engine) -> AsyncIterator[AsyncClient]:
    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app = FastAPI()
    app.include_router(notes_router, prefix="/api/v1/knowsys")
    app.dependency_overrides[get_session] = override_get_session

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


async def _insert_note(session: AsyncSession, title: str) -> uuid.UUID:
    note = Note(
        id=uuid.uuid4(),
        title=title,
        body=title,
        updated_at=datetime.datetime.now(datetime.UTC),
        created_at=datetime.datetime.now(datetime.UTC),
    )
    session.add(note)
    await session.commit()
    return note.id


@pytest.mark.asyncio
async def test_notes_list_empty(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/knowsys/notes")
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"] == []
    assert data["next_cursor"] is None


@pytest.mark.asyncio
async def test_notes_list_returns_note(client: AsyncClient, test_engine) -> None:
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as s:
        await _insert_note(s, "Alpha")

    resp = await client.get("/api/v1/knowsys/notes")
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["title"] == "Alpha"


@pytest.mark.asyncio
async def test_notes_list_limit(client: AsyncClient, test_engine) -> None:
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as s:
        for i in range(3):
            await _insert_note(s, f"Note {i}")

    resp = await client.get("/api/v1/knowsys/notes?limit=2")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) == 2
    assert data["next_cursor"] is not None


@pytest.mark.asyncio
async def test_notes_list_cursor_pagination(client: AsyncClient, test_engine) -> None:
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as s:
        for i in range(3):
            note_time = datetime.datetime.now(datetime.UTC) - datetime.timedelta(seconds=3 - i)
            note = Note(
                id=uuid.uuid4(),
                title=f"Page {i}",
                body=f"Page {i}",
                updated_at=note_time,
                created_at=note_time,
            )
            s.add(note)
        await s.commit()

    first = await client.get("/api/v1/knowsys/notes?limit=2")
    cursor = first.json()["next_cursor"]
    assert cursor is not None

    second = await client.get(f"/api/v1/knowsys/notes?limit=2&cursor={cursor}")
    assert second.status_code == 200
    items2 = second.json()["items"]
    assert len(items2) == 1

    all_ids = [i["id"] for i in first.json()["items"]] + [i["id"] for i in items2]
    assert len(set(all_ids)) == 3
