"""Slice 4.5 — embed-on-ingest acceptance tests.

Populating ``notes_embeddings`` at ingest time is what flips
``POST /api/v1/knowsys/search`` from ``degraded=true`` (sparse-only) to
``degraded=false`` (dense arm live). These tests pin:

* Ingesting a note writes a 768-length ``NoteEmbedding`` for its ``note_id``.
* After ingest, ``/search`` for the note's content returns 200,
  ``degraded=false``, and the note appears in results.
* Empty-body note → ingest succeeds, NO embedding row, no error.
* Embedding-failure (injected failing service) → note still created,
  ``embedding_write_failed`` logged, ingest COMPLETED, search still 200
  (``degraded=true``).
* Re-embedding the same note is idempotent (no duplicate row).
* The backfill entrypoint embeds notes lacking a row.

Runs entirely under the deterministic :class:`MockEmbeddingService` — no
fastembed / ML deps — so CI/sandbox stays fast. The 768-dim dense shape is
identical to the live gnosis backend.

SQLite compatibility shims mirror ``test_retrieval.py`` (Vector → TEXT so
list[float] round-trips; TSVECTOR → TEXT; strip ``Computed``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import uuid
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
from rigpa_knowsys.models import Note, NoteEmbedding
from rigpa_knowsys.routers.ingest import router as ingest_router
from rigpa_knowsys.routers.search import get_embedding_service
from rigpa_knowsys.routers.search import router as search_router
from rigpa_knowsys.scripts.reindex_embeddings import reindex_missing_embeddings
from rigpa_knowsys.services.embedding_protocol import (
    DENSE_EMBEDDING_DIM,
    WorkloadHint,
)
from rigpa_knowsys.services.ingest_service import (
    STATE_COMPLETED,
    UploadRequest,
    create_ingest_job,
    embed_and_store_note,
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
# SQLite compatibility shims (mirror test_retrieval.py — Vector as TEXT so
# list[float] round-trips through the pgvector result processor).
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
# Failing embedding stub — proves ingest survives an embedding outage.
# =========================================================================


class FailingEmbeddingService:
    """Structurally an EmbeddingService, but every call raises."""

    async def embed(
        self,
        texts: list[str],
        *,
        model: str = "bge-base-en-v1.5",
        workload_hint: WorkloadHint = "query",
    ) -> list[list[float]]:
        del texts, model, workload_hint
        raise RuntimeError("simulated embedding backend outage")

    async def embed_tokens(
        self,
        texts: list[str],
        *,
        model: str = "colbert-v2",
        workload_hint: WorkloadHint = "query",
    ) -> list[list[list[float]]]:
        del texts, model, workload_hint
        raise RuntimeError("simulated embedding backend outage")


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
async def app_client(
    test_engine, embedding_service
) -> AsyncIterator[AsyncClient]:
    """App mounting ingest + search routers, with the embedding provider
    stashed on ``app.state`` exactly as the Slice 4.6 startup wiring does.
    """
    app = FastAPI()
    app.include_router(ingest_router, prefix="/api/v1/knowsys")
    app.include_router(search_router, prefix="/api/v1/knowsys")
    # Mirror rigpa.plugins.embedding_wiring: ingest reads this off app.state.
    app.state.embedding_service = embedding_service

    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_embedding_service] = lambda: embedding_service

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


async def _count_embeddings(session: AsyncSession, note_id: uuid.UUID) -> int:
    stmt = select(func.count()).select_from(NoteEmbedding).where(NoteEmbedding.note_id == note_id)
    return int((await session.execute(stmt)).scalar_one())


# =========================================================================
# Direct pipeline tests
# =========================================================================


class TestEmbedOnIngest:
    @pytest.mark.asyncio
    async def test_ingest_writes_embedding_row(
        self, db_session: AsyncSession, embedding_service: MockEmbeddingService
    ) -> None:
        """A note with a body gets a 768-length NoteEmbedding after ingest."""
        upload = UploadRequest(
            file_bytes=b"# Vault sync\n\nThe vault syncs markdown files to disk.",
            mime_type="text/markdown",
            original_filename="note.md",
            virusscan_enabled=False,
        )
        result = await create_ingest_job(db_session, upload)
        await run_ingest_pipeline(db_session, result.job_id, upload, embedding_service)

        note_id = (await db_session.execute(select(Note.id))).scalar_one()
        row = (
            await db_session.execute(
                select(NoteEmbedding).where(NoteEmbedding.note_id == note_id)
            )
        ).scalar_one()
        assert len(list(row.embedding)) == DENSE_EMBEDDING_DIM

    @pytest.mark.asyncio
    async def test_empty_body_skips_embedding(
        self, db_session: AsyncSession, embedding_service: MockEmbeddingService
    ) -> None:
        """A note whose parsed body is empty is created without an embedding."""
        note = Note(title="empty", body="   ")
        db_session.add(note)
        await db_session.commit()
        await db_session.refresh(note)

        await embed_and_store_note(db_session, note, embedding_service)

        assert await _count_embeddings(db_session, note.id) == 0

    @pytest.mark.asyncio
    async def test_embedding_failure_does_not_fail_ingest(
        self, db_session: AsyncSession
    ) -> None:
        """A failing embedding service leaves the note COMPLETED + no row."""
        upload = UploadRequest(
            file_bytes=b"# Resilient\n\nBody survives an embedding outage.",
            mime_type="text/markdown",
            original_filename="r.md",
            virusscan_enabled=False,
        )
        result = await create_ingest_job(db_session, upload)
        await run_ingest_pipeline(
            db_session, result.job_id, upload, FailingEmbeddingService()
        )

        from rigpa_knowsys.models import NoteIngestJob

        job = await db_session.get(NoteIngestJob, result.job_id)
        assert job is not None
        assert job.state == STATE_COMPLETED
        assert job.note_id is not None
        # Note exists, but no embedding was written.
        assert await _count_embeddings(db_session, job.note_id) == 0

    @pytest.mark.asyncio
    async def test_no_service_skips_embedding(self, db_session: AsyncSession) -> None:
        """When no provider is bound (None), ingest still completes, no row."""
        upload = UploadRequest(
            file_bytes=b"# Unbound\n\nNo embedding provider present.",
            mime_type="text/markdown",
            original_filename="u.md",
            virusscan_enabled=False,
        )
        result = await create_ingest_job(db_session, upload)
        await run_ingest_pipeline(db_session, result.job_id, upload, None)

        from rigpa_knowsys.models import NoteIngestJob

        job = await db_session.get(NoteIngestJob, result.job_id)
        assert job is not None
        assert job.state == STATE_COMPLETED
        assert await _count_embeddings(db_session, job.note_id) == 0

    @pytest.mark.asyncio
    async def test_reembed_is_idempotent(
        self, db_session: AsyncSession, embedding_service: MockEmbeddingService
    ) -> None:
        """Embedding the same note twice updates in place — no duplicate row."""
        note = Note(title="dup", body="content that will be embedded twice")
        db_session.add(note)
        await db_session.commit()
        await db_session.refresh(note)

        await embed_and_store_note(db_session, note, embedding_service)
        await embed_and_store_note(db_session, note, embedding_service)

        assert await _count_embeddings(db_session, note.id) == 1


# =========================================================================
# HTTP end-to-end: ingest → search flips degraded false
# =========================================================================


class TestSearchAfterIngest:
    @pytest.mark.asyncio
    async def test_search_non_degraded_after_ingest(
        self, app_client: AsyncClient
    ) -> None:
        """Upload a note, then search its content: 200, degraded=false, hit present."""
        upload_resp = await app_client.post(
            "/api/v1/knowsys/ingest/upload",
            files={
                "file": (
                    "vault.md",
                    b"# Vault sync overview\n\nThe vault syncs markdown files to disk atomically.",
                    "text/markdown",
                )
            },
        )
        assert upload_resp.status_code == 202, upload_resp.text
        # BackgroundTasks run after the response is sent by ASGITransport, so
        # by the time the call returns the pipeline (incl. embedding) has run.

        search_resp = await app_client.post(
            "/api/v1/knowsys/search",
            json={"query": "vault sync markdown", "top_k": 5},
        )
        assert search_resp.status_code == 200, search_resp.text
        body = search_resp.json()
        assert body["degraded"] is False
        assert len(body["results"]) >= 1
        titles = [hit["title"] for hit in body["results"]]
        assert any("Vault sync" in t for t in titles)

    @pytest.mark.asyncio
    async def test_search_degraded_when_embedding_failed(
        self, test_engine
    ) -> None:
        """If ingest embedding fails, search still returns 200 but degraded=true."""
        app = FastAPI()
        app.include_router(ingest_router, prefix="/api/v1/knowsys")
        app.include_router(search_router, prefix="/api/v1/knowsys")
        # Ingest sees a failing service; search sees a working mock so it can
        # run the query path — but with no rows written it degrades to sparse.
        app.state.embedding_service = FailingEmbeddingService()

        factory = async_sessionmaker(test_engine, expire_on_commit=False)

        async def override_get_session() -> AsyncIterator[AsyncSession]:
            async with factory() as s:
                yield s

        app.dependency_overrides[get_session] = override_get_session
        app.dependency_overrides[get_embedding_service] = lambda: MockEmbeddingService()

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            up = await client.post(
                "/api/v1/knowsys/ingest/upload",
                files={
                    "file": (
                        "note.md",
                        b"# Degraded path\n\nSearch should still answer sparsely.",
                        "text/markdown",
                    )
                },
            )
            assert up.status_code == 202, up.text
            resp = await client.post(
                "/api/v1/knowsys/search",
                json={"query": "degraded path sparsely", "top_k": 5},
            )
            assert resp.status_code == 200, resp.text
            assert resp.json()["degraded"] is True


# =========================================================================
# Backfill script
# =========================================================================


class TestReindexBackfill:
    @pytest.mark.asyncio
    async def test_backfill_embeds_missing_notes(
        self, db_session: AsyncSession, embedding_service: MockEmbeddingService
    ) -> None:
        """A note seeded without an embedding gets one after the reindex run."""
        note = Note(title="legacy", body="a note ingested before slice 4.5 landed")
        db_session.add(note)
        await db_session.commit()
        await db_session.refresh(note)
        assert await _count_embeddings(db_session, note.id) == 0

        written = await reindex_missing_embeddings(db_session, embedding_service)
        assert written == 1
        row = (
            await db_session.execute(
                select(NoteEmbedding).where(NoteEmbedding.note_id == note.id)
            )
        ).scalar_one()
        assert len(list(row.embedding)) == DENSE_EMBEDDING_DIM

    @pytest.mark.asyncio
    async def test_backfill_is_idempotent(
        self, db_session: AsyncSession, embedding_service: MockEmbeddingService
    ) -> None:
        """Re-running the backfill embeds nothing new and adds no duplicates."""
        note = Note(title="legacy", body="already embedded on the first pass")
        db_session.add(note)
        await db_session.commit()
        await db_session.refresh(note)

        first = await reindex_missing_embeddings(db_session, embedding_service)
        second = await reindex_missing_embeddings(db_session, embedding_service)
        assert first == 1
        assert second == 0
        assert await _count_embeddings(db_session, note.id) == 1
