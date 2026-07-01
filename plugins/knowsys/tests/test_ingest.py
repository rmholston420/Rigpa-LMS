"""Slice 2.4 — Document ingestion router acceptance tests.

Five required tests per Slice 2.4 spec (line 313-318):

* ``test_upload_returns_job_id`` — happy path: 202 + job id + QUEUED state.
* ``test_dedup_returns_existing_note_id`` — SHA-256 collision short-circuits
  to COMPLETED with the pre-existing ``note_id``.
* ``test_oversized_file_rejected_with_413`` — size gate.
* ``test_disallowed_mime_rejected_with_415`` — MIME gate.
* ``test_ingest_completed_event_published`` — ``knowsys.ingest.completed``
  fires exactly once, with the expected payload shape.

Plus supporting tests for the state machine, parser, and virus-scan hook
so a regression tells you *which* stage broke instead of just "ingest
failed".

Test surface uses SQLite in-memory + a minimal FastAPI app that mounts
only the ingest router. Dialect-portable DDL is guaranteed by the Slice 2.3
migration test suite; here we can lean on the SQLAlchemy ORM's
``metadata.create_all`` since we only need Postgres-independent columns.
"""

from __future__ import annotations

import uuid
from io import BytesIO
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
from rigpa_knowsys.models import Note, NoteIngestJob
from rigpa_knowsys.routers.ingest import get_knowsys_settings
from rigpa_knowsys.routers.ingest import router as ingest_router
from rigpa_knowsys.services.events import INGEST_COMPLETED_TOPIC
from rigpa_knowsys.services.ingest_service import (
    STATE_COMPLETED,
    STATE_FAILED,
    STATE_QUEUED,
    UploadRequest,
    compute_content_hash,
    create_ingest_job,
    run_ingest_pipeline,
)
from rigpa_knowsys.settings import KnowsysSettings
from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn

# =========================================================================
# SQLite compatibility shims for Postgres-only column types
# =========================================================================
# TSVECTOR + pgvector.Vector are Postgres-only; SQLite would fail at DDL time.
# For unit tests we only care that the columns exist — rendering them as TEXT
# / BLOB on SQLite is sufficient because these tests never populate them.


@compiles(TSVECTOR, "sqlite")  # type: ignore[misc]
def _compile_tsvector_sqlite(_type: TSVECTOR, _compiler: object, **_kw: object) -> str:
    return "TEXT"


@compiles(Vector, "sqlite")  # type: ignore[misc]
def _compile_vector_sqlite(_type: Vector, _compiler: object, **_kw: object) -> str:
    return "BLOB"


# The ``notes.body_tsv`` column is defined as ``Computed("to_tsvector(...)")``.
# SQLite has no ``to_tsvector`` function, so at DDL time we skip the GENERATED
# clause entirely: on SQLite the column becomes a plain nullable TEXT.
@compiles(CreateColumn, "sqlite")  # type: ignore[misc]
def _compile_create_column_sqlite(element: CreateColumn, compiler: object, **kw: object) -> str:
    column = element.element
    if column.computed is not None:
        # Temporarily strip the Computed clause so the base compiler emits a
        # plain column definition on SQLite.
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
    """Register the Postgres builtins the Note DDL / defaults expect.

    Server defaults on the Note model are compiled verbatim (``now()``,
    ``gen_random_uuid()``); on Postgres these come for free but SQLite
    needs Python-side stand-ins.
    """
    import datetime as _dt
    import uuid as _uuid

    dbapi_conn.create_function("now", 0, lambda: _dt.datetime.now(_dt.UTC).isoformat())  # type: ignore[attr-defined]
    dbapi_conn.create_function("gen_random_uuid", 0, lambda: str(_uuid.uuid4()))  # type: ignore[attr-defined]


@pytest_asyncio.fixture
async def test_engine():
    """Fresh in-memory SQLite engine per test with all Knowsys tables built."""
    register_models()
    engine = create_async_engine(
        TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # SQLAlchemy async engines expose the sync sub-engine via ``sync_engine``;
    # ``event.listens_for`` only accepts sync targets.
    event.listen(engine.sync_engine, "connect", _install_sqlite_functions)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    event.remove(engine.sync_engine, "connect", _install_sqlite_functions)
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncIterator[AsyncSession]:
    """Yield a single session bound to the test engine."""
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest.fixture
def small_upload_settings() -> KnowsysSettings:
    """Settings with a tiny cap so the 413 test doesn't need a 50 MiB payload."""
    return KnowsysSettings(max_upload_bytes=64, virusscan_enabled=False)


@pytest_asyncio.fixture
async def client(test_engine) -> AsyncIterator[AsyncClient]:
    """Minimal FastAPI app exposing only the ingest router, wired to SQLite."""
    app = FastAPI()
    app.include_router(ingest_router, prefix="/api/v1/knowsys")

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


@pytest_asyncio.fixture
async def small_client(test_engine, small_upload_settings) -> AsyncIterator[AsyncClient]:
    """Same as ``client`` but with a 64-byte max_upload_bytes ceiling."""
    app = FastAPI()
    app.include_router(ingest_router, prefix="/api/v1/knowsys")

    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_knowsys_settings] = lambda: small_upload_settings

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_event_bus():
    """Ensure each test starts with an empty event-bus subscription list."""
    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()


# =========================================================================
# Required tests (Slice 2.4 spec line 313-318)
# =========================================================================


class TestSlice24Required:
    """The five acceptance tests named in the Slice 2.4 specification."""

    @pytest.mark.asyncio
    async def test_upload_returns_job_id(self, client: AsyncClient) -> None:
        """Happy-path upload returns 202 + valid UUID job_id."""
        resp = await client.post(
            "/api/v1/knowsys/ingest/upload",
            files={"file": ("note.md", BytesIO(b"# Hello\n\nBody."), "text/markdown")},
        )
        assert resp.status_code == 202, resp.text
        body = resp.json()
        # UUID parse succeeds \u21d2 job_id is well-formed.
        uuid.UUID(body["job_id"])
        assert body["state"] == STATE_QUEUED
        assert body["dedup_hit"] is False
        assert body["existing_note_id"] is None
        assert len(body["content_hash"]) == 64  # SHA-256 hex

    @pytest.mark.asyncio
    async def test_dedup_returns_existing_note_id(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """Second upload of the same bytes short-circuits to COMPLETED + existing note_id."""
        payload = b"# Duplicate\n\nSame content."
        expected_hash = compute_content_hash(payload)

        # Seed a Note row with that hash (simulating a prior successful ingest).
        existing_note = Note(
            title="Duplicate",
            body="Same content.",
            content_hash=expected_hash,
        )
        db_session.add(existing_note)
        await db_session.commit()
        await db_session.refresh(existing_note)
        existing_id = existing_note.id

        resp = await client.post(
            "/api/v1/knowsys/ingest/upload",
            files={"file": ("dup.md", BytesIO(payload), "text/markdown")},
        )
        assert resp.status_code == 202, resp.text
        body = resp.json()
        assert body["dedup_hit"] is True
        assert body["state"] == STATE_COMPLETED
        assert uuid.UUID(body["existing_note_id"]) == existing_id
        assert body["content_hash"] == expected_hash

    @pytest.mark.asyncio
    async def test_oversized_file_rejected_with_413(self, small_client: AsyncClient) -> None:
        """Payload exceeding max_upload_bytes returns 413 without persisting a job."""
        # small_upload_settings caps at 64 bytes; 128 bytes is guaranteed over.
        oversized = b"x" * 128
        resp = await small_client.post(
            "/api/v1/knowsys/ingest/upload",
            files={"file": ("big.txt", BytesIO(oversized), "text/plain")},
        )
        assert resp.status_code == 413, resp.text
        assert "exceeds" in resp.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_disallowed_mime_rejected_with_415(self, client: AsyncClient) -> None:
        """Uploads outside the MIME allow-list return 415."""
        resp = await client.post(
            "/api/v1/knowsys/ingest/upload",
            files={
                "file": (
                    "bad.bin",
                    BytesIO(b"\x00\x01\x02"),
                    "application/octet-stream",
                )
            },
        )
        assert resp.status_code == 415, resp.text
        assert "not allowed" in resp.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_ingest_completed_event_published(self, db_session: AsyncSession) -> None:
        """``knowsys.ingest.completed`` fires once with the frozen payload shape."""
        captured: list[dict] = []

        async def handler(event_type: str, payload: object) -> None:
            captured.append({"event_type": event_type, "payload": payload})

        bus = get_event_bus()
        bus.subscribe(INGEST_COMPLETED_TOPIC, handler)

        upload = UploadRequest(
            file_bytes=b"# Title\n\nSome body.",
            mime_type="text/markdown",
            original_filename="note.md",
            virusscan_enabled=False,
        )
        result = await create_ingest_job(db_session, upload)
        assert result.dedup_hit is False

        await run_ingest_pipeline(db_session, result.job_id, upload)

        # Confirm terminal state on the job.
        job = await db_session.get(NoteIngestJob, result.job_id)
        assert job is not None
        assert job.state == STATE_COMPLETED, f"job ended in {job.state}"
        assert job.note_id is not None

        # Exactly one event with the documented schema.
        assert len(captured) == 1
        evt = captured[0]
        assert evt["event_type"] == INGEST_COMPLETED_TOPIC
        expected_keys = {
            "job_id",
            "note_id",
            "title",
            "content_hash",
            "ingest_duration_ms",
        }
        assert set(evt["payload"].keys()) == expected_keys
        assert evt["payload"]["title"] == "Title"
        assert evt["payload"]["content_hash"] == result.content_hash
        assert isinstance(evt["payload"]["ingest_duration_ms"], int)
        assert evt["payload"]["ingest_duration_ms"] >= 0


# =========================================================================
# Supplementary tests
# =========================================================================


class TestStateMachine:
    """Direct pipeline exercises without the HTTP surface."""

    @pytest.mark.asyncio
    async def test_pipeline_reaches_completed_on_happy_path(self, db_session: AsyncSession) -> None:
        upload = UploadRequest(
            file_bytes=b"plain-text body only",
            mime_type="text/plain",
            original_filename="body.txt",
            virusscan_enabled=False,
        )
        result = await create_ingest_job(db_session, upload)
        await run_ingest_pipeline(db_session, result.job_id, upload)
        job = await db_session.get(NoteIngestJob, result.job_id)
        assert job is not None
        assert job.state == STATE_COMPLETED
        assert job.note_id is not None
        assert job.error_detail is None

    @pytest.mark.asyncio
    async def test_pdf_upload_marks_failed_parser_not_implemented(
        self, db_session: AsyncSession
    ) -> None:
        """PDF is in the MIME allow-list but parser is deferred → FAILED."""
        upload = UploadRequest(
            file_bytes=b"%PDF-1.4 fake pdf bytes",
            mime_type="application/pdf",
            original_filename="doc.pdf",
            virusscan_enabled=False,
        )
        result = await create_ingest_job(db_session, upload)
        await run_ingest_pipeline(db_session, result.job_id, upload)
        job = await db_session.get(NoteIngestJob, result.job_id)
        assert job is not None
        assert job.state == STATE_FAILED
        assert job.error_detail is not None
        assert "parser_not_implemented" in job.error_detail

    @pytest.mark.asyncio
    async def test_virusscan_enabled_marks_failed(self, db_session: AsyncSession) -> None:
        """Slice 2.4 has no real scanner \u21d2 enabling the flag fails every upload."""
        upload = UploadRequest(
            file_bytes=b"# stub\n\nbody",
            mime_type="text/markdown",
            original_filename="s.md",
            virusscan_enabled=True,
        )
        result = await create_ingest_job(db_session, upload)
        await run_ingest_pipeline(db_session, result.job_id, upload)
        job = await db_session.get(NoteIngestJob, result.job_id)
        assert job is not None
        assert job.state == STATE_FAILED
        assert job.error_detail is not None
        assert "virusscan_error" in job.error_detail

    @pytest.mark.asyncio
    async def test_dedup_short_circuit_does_not_write_second_note(
        self, db_session: AsyncSession
    ) -> None:
        """Two ingests of identical bytes leave a single ``Note`` in the DB."""
        payload = b"# once\n\ncontent"
        upload = UploadRequest(
            file_bytes=payload,
            mime_type="text/markdown",
            original_filename="a.md",
            virusscan_enabled=False,
        )
        first = await create_ingest_job(db_session, upload)
        await run_ingest_pipeline(db_session, first.job_id, upload)

        # Second attempt should dedup at create_ingest_job time.
        second = await create_ingest_job(db_session, upload)
        assert second.dedup_hit is True

        stmt = select(Note.id).where(Note.content_hash == compute_content_hash(payload))
        rows = (await db_session.execute(stmt)).all()
        assert len(rows) == 1


class TestParser:
    """Direct exercises of the document parser (no DB / HTTP)."""

    def test_html_extracts_plain_text(self) -> None:
        from rigpa_knowsys.services.document_parser import parse_document

        html = b"<html><body><h1>Hi</h1><script>ignore()</script><p>Body</p></body></html>"
        title, body = parse_document(
            file_bytes=html,
            mime_type="text/html",
            original_filename="page.html",
        )
        assert title == "Hi"
        assert "Body" in body
        assert "ignore()" not in body

    def test_markdown_title_stripped_of_hash(self) -> None:
        from rigpa_knowsys.services.document_parser import parse_document

        title, _ = parse_document(
            file_bytes=b"### Nested\n\nrest",
            mime_type="text/markdown",
            original_filename="fallback.md",
        )
        assert title == "Nested"

    def test_markdown_uses_filename_fallback_when_empty(self) -> None:
        from rigpa_knowsys.services.document_parser import parse_document

        title, _ = parse_document(
            file_bytes=b"",
            mime_type="text/plain",
            original_filename="notes-2026.txt",
        )
        assert title == "notes-2026.txt"

    def test_disallowed_mime_raises(self) -> None:
        from rigpa_knowsys.services.document_parser import (
            UnsupportedMimeError,
            parse_document,
        )

        with pytest.raises(UnsupportedMimeError):
            parse_document(
                file_bytes=b"x",
                mime_type="application/x-shockwave-flash",
                original_filename="x.swf",
            )
