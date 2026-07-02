"""Slice 2.6 wiring — backlink-on-ingest acceptance tests.

The HTTP ingest pipeline (``run_ingest_pipeline``) now extracts each note's
``[[wikilinks]]`` into ``notes_links`` and back-fills previously-broken links
that pointed at the new note's title. These tests pin the observable
behaviour the wiring gap used to break:

* Ingesting note B whose body links ``[[Alpha]]`` makes B a backlink of A
  once both exist (``GET /graph/{A_id}/backlinks`` → B, count 1).
* Order independence: ingest B (broken link) BEFORE A; ingesting A
  back-fills the broken link so A shows B as a backlink.
* Non-fatal contract: if the graph resync raises, the ingest job still
  reaches ``COMPLETED`` and the note + embedding are unaffected.

SQLite compatibility shims mirror ``test_embed_on_ingest.py`` /
``test_watcher.py`` (Vector → TEXT, TSVECTOR → TEXT, strip ``Computed``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pgvector.sqlalchemy import Vector
from rigpa.core.database import get_session
from rigpa.core.events import get_event_bus
from rigpa.db.base import Base
from rigpa_knowsys.db import register_models
from rigpa_knowsys.models import Note, NoteEmbedding, NoteIngestJob
from rigpa_knowsys.routers.graph import router as graph_router
from rigpa_knowsys.routers.ingest import router as ingest_router
from rigpa_knowsys.services.ingest_service import (
    STATE_COMPLETED,
    UploadRequest,
    create_ingest_job,
    run_ingest_pipeline,
)
from sqlalchemy import event, func, select
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn
from tests.mocks.mock_embedding_service import MockEmbeddingService

# =========================================================================
# SQLite compatibility shims (mirror test_embed_on_ingest / test_watcher)
# =========================================================================


@compiles(TSVECTOR, "sqlite")  # type: ignore[misc]
def _compile_tsvector_sqlite(_type: TSVECTOR, _compiler: object, **_kw: object) -> str:
    return "TEXT"


@compiles(Vector, "sqlite")  # type: ignore[misc]
def _compile_vector_sqlite(_type: Vector, _compiler: object, **_kw: object) -> str:
    return "TEXT"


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


# =========================================================================
# Fixtures
# =========================================================================


TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


def _install_sqlite_functions(dbapi_conn: object, _record: object) -> None:
    import datetime as _dt
    import uuid as _uuid

    dbapi_conn.create_function(  # type: ignore[attr-defined]
        "now", 0, lambda: _dt.datetime.now(_dt.UTC).isoformat()
    )
    dbapi_conn.create_function(  # type: ignore[attr-defined]
        "gen_random_uuid", 0, lambda: str(_uuid.uuid4())
    )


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
async def db_session(test_engine) -> AsyncIterator[AsyncSession]:
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest.fixture
def embedding_service() -> MockEmbeddingService:
    return MockEmbeddingService()


@pytest_asyncio.fixture
async def app_client(test_engine, embedding_service) -> AsyncIterator[AsyncClient]:
    """App mounting the ingest + graph routers, with the embedding provider
    stashed on ``app.state`` exactly as the startup wiring does. No
    ``graph_client`` is bound, so the pipeline defaults to a NoopGraphClient —
    notes_links still persist to Postgres.
    """
    app = FastAPI()
    app.include_router(ingest_router, prefix="/api/v1/knowsys")
    app.include_router(graph_router, prefix="/api/v1/knowsys")
    app.state.embedding_service = embedding_service

    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = override_get_session

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_event_bus():
    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()


async def _note_id_by_title(session: AsyncSession, title: str):
    return (
        await session.execute(select(Note.id).where(Note.title == title))
    ).scalar_one()


def _upload_bytes(body: bytes) -> dict:
    return {"file": ("note.md", body, "text/markdown")}


# =========================================================================
# HTTP round-trip: two ingests → backlink appears
# =========================================================================


class TestBacklinkOnIngest:
    @pytest.mark.asyncio
    async def test_backlink_created_after_two_ingests(
        self, app_client: AsyncClient, test_engine
    ) -> None:
        """Ingest A then B (B links [[Alpha]]); A's backlinks lists B, count 1."""
        a = await app_client.post(
            "/api/v1/knowsys/ingest/upload",
            files=_upload_bytes(b"# Alpha\n\nThe alpha note."),
        )
        assert a.status_code == 202, a.text
        b = await app_client.post(
            "/api/v1/knowsys/ingest/upload",
            files=_upload_bytes(b"# Beta\n\nSee [[Alpha]] for the details."),
        )
        assert b.status_code == 202, b.text

        factory = async_sessionmaker(test_engine, expire_on_commit=False)
        async with factory() as s:
            a_id = await _note_id_by_title(s, "Alpha")
            b_id = await _note_id_by_title(s, "Beta")

        resp = await app_client.get(f"/api/v1/knowsys/graph/{a_id}/backlinks")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["count"] == 1
        assert body["backlinks"][0]["source_note_id"] == str(b_id)
        assert body["backlinks"][0]["is_broken"] is False

    @pytest.mark.asyncio
    async def test_backlink_order_independent(
        self, app_client: AsyncClient, test_engine
    ) -> None:
        """Ingest B (broken [[Alpha]]) BEFORE A; ingesting A back-fills it."""
        b = await app_client.post(
            "/api/v1/knowsys/ingest/upload",
            files=_upload_bytes(b"# Beta\n\nSee [[Alpha]] for the details."),
        )
        assert b.status_code == 202, b.text

        # Alpha does not exist yet — B's link is broken, so A has no backlinks.
        factory = async_sessionmaker(test_engine, expire_on_commit=False)
        async with factory() as s:
            b_id = await _note_id_by_title(s, "Beta")

        a = await app_client.post(
            "/api/v1/knowsys/ingest/upload",
            files=_upload_bytes(b"# Alpha\n\nThe alpha note, ingested second."),
        )
        assert a.status_code == 202, a.text

        async with factory() as s:
            a_id = await _note_id_by_title(s, "Alpha")

        resp = await app_client.get(f"/api/v1/knowsys/graph/{a_id}/backlinks")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["count"] == 1
        assert body["backlinks"][0]["source_note_id"] == str(b_id)
        assert body["backlinks"][0]["is_broken"] is False


# =========================================================================
# Non-fatal contract: a raising resync never fails the ingest
# =========================================================================


class TestBacklinkResyncNonFatal:
    @pytest.mark.asyncio
    async def test_resync_failure_does_not_fail_ingest(
        self,
        db_session: AsyncSession,
        embedding_service: MockEmbeddingService,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """If the graph resync raises, ingest still COMPLETED + note/embedding intact."""

        async def _boom(*_args: object, **_kwargs: object):
            raise RuntimeError("simulated graph resync outage")

        # Patch the entrypoint the pipeline calls first; the wrapper's
        # try/except must swallow this and let the job finish.
        monkeypatch.setattr(
            "rigpa_knowsys.services.ingest_service.resync_note_links", _boom
        )

        upload = UploadRequest(
            file_bytes=b"# Resilient\n\nBody survives a backlink resync outage.",
            mime_type="text/markdown",
            original_filename="r.md",
            virusscan_enabled=False,
        )
        result = await create_ingest_job(db_session, upload)
        await run_ingest_pipeline(db_session, result.job_id, upload, embedding_service)

        job = await db_session.get(NoteIngestJob, result.job_id)
        assert job is not None
        assert job.state == STATE_COMPLETED
        assert job.note_id is not None
        # Embedding (which ran before the failing resync) is unaffected.
        count = int(
            (
                await db_session.execute(
                    select(func.count())
                    .select_from(NoteEmbedding)
                    .where(NoteEmbedding.note_id == job.note_id)
                )
            ).scalar_one()
        )
        assert count == 1
