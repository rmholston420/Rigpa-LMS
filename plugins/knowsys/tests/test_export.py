"""Slice 2.7 — Signed export/import envelope acceptance tests.

Four required tests per spec §7 line 412-416:

* ``test_export_envelope_signature_verifies``
* ``test_tampered_envelope_signature_fails``
* ``test_import_round_trip_preserves_note_bodies``
* ``test_export_records_audit_row``

Plus supplementary tests covering:

* Schema-level guarantees (signed field set, ``signed_payload`` omits the
  signature, JCS canonicalisation is deterministic under dict-key order).
* ``compute_export_content_hash`` is stable, ``build_export_envelope``
  respects ``include_attachments``.
* Import is idempotent (second call skips all duplicates).
* Import rejects a tampered envelope with :class:`ImportSignatureError` /
  HTTP 400.
* Export endpoint returns 503 when the private-key dependency is missing.

SQLite compatibility shims mirror ``test_watcher`` — TSVECTOR/Vector compile
to TEXT, ``Computed`` clauses are stripped.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pgvector.sqlalchemy import Vector
from rigpa.core.database import get_session
from rigpa.db.base import Base
from rigpa.domains.governance.constitution.signing import canonicalize
from rigpa_knowsys.db import register_models
from rigpa_knowsys.models import (
    ExportEnvelope as ExportEnvelopeRow,
)
from rigpa_knowsys.models import (
    Note,
    NoteAttachment,
    NoteTag,
    NoteTagAssoc,
)
from rigpa_knowsys.routers.export import (
    get_constitution_private_key,
    get_constitution_public_key,
)
from rigpa_knowsys.routers.export import (
    router as export_router,
)
from rigpa_knowsys.schemas.export import (
    EXPORT_SCHEMA_VERSION,
    EXPORT_SIGNED_FIELDS,
    ExportEnvelope,
    ExportRequest,
    NoteExportItem,
)
from rigpa_knowsys.services.export_service import (
    ImportSignatureError,
    build_export_envelope,
    compute_export_content_hash,
    import_envelope,
    sign_envelope,
    verify_envelope_signature,
)
from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


# =========================================================================
# SQLite compatibility shims (mirror test_watcher / test_retrieval)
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
    """In-memory SQLite engine with all Knowsys tables built."""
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
def keypair() -> tuple[Ed25519PrivateKey, Ed25519PublicKey]:
    """Ephemeral Ed25519 keypair generated per test."""
    priv = Ed25519PrivateKey.generate()
    return priv, priv.public_key()


@pytest.fixture
def keypair_pem_paths(
    tmp_path: Path,
    keypair: tuple[Ed25519PrivateKey, Ed25519PublicKey],
) -> tuple[Path, Path]:
    """Write the ephemeral keypair to PEM files and return ``(priv, pub)`` paths."""
    priv, pub = keypair
    priv_path = tmp_path / "priv.pem"
    pub_path = tmp_path / "pub.pem"
    priv_path.write_bytes(priv.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()))
    pub_path.write_bytes(pub.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    return priv_path, pub_path


@pytest_asyncio.fixture
async def client(
    test_engine,
    keypair: tuple[Ed25519PrivateKey, Ed25519PublicKey],
) -> AsyncIterator[AsyncClient]:
    """FastAPI app mounting the export router only, wired to SQLite + fixture keypair."""
    priv, pub = keypair
    app = FastAPI()
    app.include_router(export_router, prefix="/api/v1/knowsys")

    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_constitution_private_key] = lambda: priv
    app.dependency_overrides[get_constitution_public_key] = lambda: pub

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


# =========================================================================
# Helpers
# =========================================================================


async def _seed_note(
    session: AsyncSession,
    *,
    title: str,
    body: str,
    tags: list[str] | None = None,
    note_id: uuid.UUID | None = None,
) -> Note:
    note = Note(
        id=note_id or uuid.uuid4(),
        title=title,
        body=body,
        content_hash=compute_export_content_hash(title, body),
        para_folder="00-inbox",
    )
    session.add(note)
    await session.flush()

    if tags:
        for name in tags:
            tag = NoteTag(id=uuid.uuid4(), name=name)
            session.add(tag)
            await session.flush()
            session.add(NoteTagAssoc(note_id=note.id, tag_id=tag.id))
    await session.flush()
    return note


# =========================================================================
# Required Slice 2.7 tests (§7 line 412-416)
# =========================================================================


class TestSlice27Required:
    """The four tests named in the Slice 2.7 spec."""

    @pytest.mark.asyncio
    async def test_export_envelope_signature_verifies(
        self,
        db_session: AsyncSession,
        keypair: tuple[Ed25519PrivateKey, Ed25519PublicKey],
    ) -> None:
        """A freshly signed envelope verifies against the matching public key."""
        priv, pub = keypair
        note = await _seed_note(db_session, title="Alpha", body="Body A")

        envelope = await build_export_envelope(
            db_session,
            note_ids=[note.id],
            include_attachments=False,
        )
        signed = await sign_envelope(db_session, envelope, priv)

        assert signed.signature != ""
        assert verify_envelope_signature(signed, pub) is True

    @pytest.mark.asyncio
    async def test_tampered_envelope_signature_fails(
        self,
        db_session: AsyncSession,
        keypair: tuple[Ed25519PrivateKey, Ed25519PublicKey],
    ) -> None:
        """Mutating any signed field after signing invalidates the signature."""
        priv, pub = keypair
        note = await _seed_note(db_session, title="Beta", body="Body B")

        envelope = await build_export_envelope(
            db_session, note_ids=[note.id], include_attachments=False
        )
        signed = await sign_envelope(db_session, envelope, priv)

        # Tamper: change a note body while keeping the same signature.
        tampered_notes = [signed.notes[0].model_copy(update={"body": "MUTATED"})]
        tampered = signed.model_copy(update={"notes": tampered_notes})

        assert verify_envelope_signature(tampered, pub) is False

    @pytest.mark.asyncio
    async def test_import_round_trip_preserves_note_bodies(
        self,
        test_engine,
        keypair: tuple[Ed25519PrivateKey, Ed25519PublicKey],
    ) -> None:
        """Export → wipe → import produces notes with identical titles/bodies."""
        priv, pub = keypair
        factory = async_sessionmaker(test_engine, expire_on_commit=False)

        # Seed and export in one session, capturing IDs.
        async with factory() as session:
            n1 = await _seed_note(session, title="Note One", body="Body One")
            n2 = await _seed_note(session, title="Note Two", body="Body Two")
            envelope = await build_export_envelope(
                session, note_ids=[n1.id, n2.id], include_attachments=False
            )
            signed = await sign_envelope(session, envelope, priv)
            await session.commit()
            expected = [(n1.title, n1.body), (n2.title, n2.body)]

        # Wipe every note.
        async with factory() as session:
            for row in (await session.execute(select(Note))).scalars().all():
                await session.delete(row)
            await session.commit()

        # Import back.
        async with factory() as session:
            imported, skipped = await import_envelope(session, signed, pub)
            await session.commit()
            assert imported == 2
            assert skipped == 0

        # Assert bodies preserved.
        async with factory() as session:
            rows = (await session.execute(select(Note).order_by(Note.title.asc()))).scalars().all()
            actual = [(r.title, r.body) for r in rows]
            assert actual == expected

    @pytest.mark.asyncio
    async def test_export_records_audit_row(
        self,
        db_session: AsyncSession,
        keypair: tuple[Ed25519PrivateKey, Ed25519PublicKey],
    ) -> None:
        """Every successful sign_envelope writes one notes_export_envelopes row."""
        priv, _ = keypair
        note = await _seed_note(db_session, title="Gamma", body="Body G")

        before = (await db_session.execute(select(ExportEnvelopeRow))).scalars().all()
        assert before == []

        envelope = await build_export_envelope(
            db_session, note_ids=[note.id], include_attachments=False
        )
        signed = await sign_envelope(db_session, envelope, priv)

        rows = (await db_session.execute(select(ExportEnvelopeRow))).scalars().all()
        assert len(rows) == 1
        audit = rows[0]
        assert audit.note_count == 1
        assert audit.signature == signed.signature
        assert len(audit.envelope_json_hash) == 64  # SHA-256 hex
        # Envelope hash matches canonical JSON hash reconstructed here.
        import hashlib

        expected_hash = hashlib.sha256(canonicalize(signed.signed_payload())).hexdigest()
        assert audit.envelope_json_hash == expected_hash


# =========================================================================
# Schema-level guarantees
# =========================================================================


class TestExportSchema:
    def test_signed_fields_declared(self) -> None:
        assert set(EXPORT_SIGNED_FIELDS) == {
            "schema_version",
            "exported_at",
            "producer",
            "notes",
            "attachments",
        }
        assert "signature" not in EXPORT_SIGNED_FIELDS

    def test_signed_payload_omits_signature(self) -> None:
        env = ExportEnvelope(exported_at=datetime.now(UTC), signature="deadbeef")
        payload = env.signed_payload()
        assert "signature" not in payload
        assert set(payload.keys()) == set(EXPORT_SIGNED_FIELDS)

    def test_canonicalisation_is_key_order_stable(self) -> None:
        env_a = ExportEnvelope(exported_at=datetime(2026, 1, 1, tzinfo=UTC))
        env_b = ExportEnvelope(
            attachments=[],
            notes=[],
            producer=env_a.producer,
            exported_at=env_a.exported_at,
            schema_version=env_a.schema_version,
        )
        assert canonicalize(env_a.signed_payload()) == canonicalize(env_b.signed_payload())

    def test_schema_version_is_pinned(self) -> None:
        env = ExportEnvelope(exported_at=datetime.now(UTC))
        assert env.schema_version == EXPORT_SCHEMA_VERSION == "1.0"

    def test_extra_fields_rejected(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ExportEnvelope.model_validate(
                {
                    "schema_version": "1.0",
                    "exported_at": datetime.now(UTC).isoformat(),
                    "producer": "rigpa-knowsys",
                    "notes": [],
                    "attachments": [],
                    "signature": "",
                    "unknown_field": "should not accept",
                }
            )


# =========================================================================
# Content-hash helper
# =========================================================================


class TestContentHash:
    def test_hash_is_deterministic(self) -> None:
        a = compute_export_content_hash("Alpha", "Body")
        b = compute_export_content_hash("Alpha", "Body")
        assert a == b
        assert len(a) == 64

    def test_hash_changes_with_title_or_body(self) -> None:
        a = compute_export_content_hash("Alpha", "Body")
        assert a != compute_export_content_hash("Alpha ", "Body")
        assert a != compute_export_content_hash("Alpha", "Body ")


# =========================================================================
# build_export_envelope semantics
# =========================================================================


class TestBuildExportEnvelope:
    @pytest.mark.asyncio
    async def test_projects_tags_alphabetically(self, db_session: AsyncSession) -> None:
        note = await _seed_note(
            db_session,
            title="Tagged",
            body="Body",
            tags=["zeta", "alpha", "mu"],
        )
        env = await build_export_envelope(db_session, note_ids=[note.id], include_attachments=False)
        assert len(env.notes) == 1
        assert env.notes[0].tags == ["alpha", "mu", "zeta"]

    @pytest.mark.asyncio
    async def test_skips_missing_ids_silently(self, db_session: AsyncSession) -> None:
        note = await _seed_note(db_session, title="Only", body="Body")
        env = await build_export_envelope(
            db_session,
            note_ids=[note.id, uuid.uuid4(), uuid.uuid4()],
            include_attachments=False,
        )
        assert len(env.notes) == 1
        assert env.notes[0].id == note.id

    @pytest.mark.asyncio
    async def test_include_attachments_flag(self, db_session: AsyncSession) -> None:
        note = await _seed_note(db_session, title="WithAtt", body="Body")
        att = NoteAttachment(
            id=uuid.uuid4(),
            note_id=note.id,
            filename="doc.pdf",
            mime_type="application/pdf",
            size_bytes=1234,
            content_hash="a" * 64,
            storage_path="/vault/doc.pdf",
        )
        db_session.add(att)
        await db_session.flush()

        env_off = await build_export_envelope(
            db_session, note_ids=[note.id], include_attachments=False
        )
        assert env_off.attachments == []

        env_on = await build_export_envelope(
            db_session, note_ids=[note.id], include_attachments=True
        )
        assert len(env_on.attachments) == 1
        assert env_on.attachments[0].filename == "doc.pdf"

    @pytest.mark.asyncio
    async def test_exported_at_defaults_to_utc_now(self, db_session: AsyncSession) -> None:
        before = datetime.now(UTC)
        env = await build_export_envelope(db_session, note_ids=[], include_attachments=False)
        after = datetime.now(UTC)
        assert before - timedelta(seconds=1) <= env.exported_at <= after + timedelta(seconds=1)
        assert env.exported_at.tzinfo is not None


# =========================================================================
# Import semantics
# =========================================================================


class TestImportSemantics:
    @pytest.mark.asyncio
    async def test_import_rejects_bad_signature(
        self,
        db_session: AsyncSession,
        keypair: tuple[Ed25519PrivateKey, Ed25519PublicKey],
    ) -> None:
        _, pub = keypair
        envelope = ExportEnvelope(
            exported_at=datetime.now(UTC),
            notes=[
                NoteExportItem(
                    id=uuid.uuid4(),
                    title="X",
                    body="Y",
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                    para_folder="00-inbox",
                )
            ],
            signature="not_a_real_signature",
        )
        with pytest.raises(ImportSignatureError):
            await import_envelope(db_session, envelope, pub)

    @pytest.mark.asyncio
    async def test_import_is_idempotent(
        self,
        test_engine,
        keypair: tuple[Ed25519PrivateKey, Ed25519PublicKey],
    ) -> None:
        priv, pub = keypair
        factory = async_sessionmaker(test_engine, expire_on_commit=False)

        async with factory() as session:
            n1 = await _seed_note(session, title="Delta", body="Body D")
            env = await build_export_envelope(session, note_ids=[n1.id], include_attachments=False)
            signed = await sign_envelope(session, env, priv)
            await session.commit()

        # First import — the note already exists (same id), so it's skipped.
        async with factory() as session:
            imported, skipped = await import_envelope(session, signed, pub)
            await session.commit()
            assert imported == 0
            assert skipped == 1

        # Second import — still skipped.
        async with factory() as session:
            imported, skipped = await import_envelope(session, signed, pub)
            await session.commit()
            assert imported == 0
            assert skipped == 1


# =========================================================================
# HTTP surface
# =========================================================================


class TestExportRouter:
    @pytest.mark.asyncio
    async def test_export_endpoint_returns_signed_envelope(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ) -> None:
        note = await _seed_note(db_session, title="Http", body="Body")
        await db_session.commit()

        payload = ExportRequest(note_ids=[note.id], include_attachments=False)
        resp = await client.post("/api/v1/knowsys/export", json=payload.model_dump(mode="json"))
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["schema_version"] == "1.0"
        assert body["producer"] == "rigpa-knowsys"
        assert body["signature"] != ""
        assert len(body["notes"]) == 1
        assert body["notes"][0]["title"] == "Http"

    @pytest.mark.asyncio
    async def test_import_endpoint_rejects_tampered(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ) -> None:
        note = await _seed_note(db_session, title="RoundTrip", body="Original")
        await db_session.commit()

        # Export first.
        payload = ExportRequest(note_ids=[note.id], include_attachments=False)
        resp = await client.post("/api/v1/knowsys/export", json=payload.model_dump(mode="json"))
        signed = resp.json()

        # Tamper.
        signed["notes"][0]["body"] = "MUTATED"

        resp2 = await client.post("/api/v1/knowsys/import", json=signed)
        assert resp2.status_code == 400
        assert "signature" in resp2.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_import_endpoint_round_trip(
        self,
        client: AsyncClient,
        test_engine,
    ) -> None:
        factory = async_sessionmaker(test_engine, expire_on_commit=False)
        async with factory() as session:
            note = await _seed_note(session, title="Epsilon", body="Body E")
            await session.commit()
            note_id = note.id

        # Export.
        resp = await client.post(
            "/api/v1/knowsys/export",
            json={"note_ids": [str(note_id)], "include_attachments": False},
        )
        assert resp.status_code == 200
        envelope_json = resp.json()

        # Delete original.
        async with factory() as session:
            for row in (await session.execute(select(Note))).scalars().all():
                await session.delete(row)
            await session.commit()

        # Import.
        resp2 = await client.post("/api/v1/knowsys/import", json=envelope_json)
        assert resp2.status_code == 200
        body = resp2.json()
        assert body["imported"] == 1
        assert body["skipped"] == 0


# =========================================================================
# Key-provider seam
# =========================================================================


class TestKeyProviders:
    @pytest.mark.asyncio
    async def test_export_returns_503_without_private_key(
        self,
        test_engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Without a private-key override, the export endpoint reports 503."""
        monkeypatch.delenv("RIGPA_CONSTITUTION_PRIVATE_KEY", raising=False)

        app = FastAPI()
        app.include_router(export_router, prefix="/api/v1/knowsys")

        factory = async_sessionmaker(test_engine, expire_on_commit=False)

        async def override_get_session() -> AsyncIterator[AsyncSession]:
            async with factory() as s:
                yield s

        app.dependency_overrides[get_session] = override_get_session
        # Deliberately do NOT override the private-key dependency.

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            resp = await c.post(
                "/api/v1/knowsys/export",
                json={"note_ids": [], "include_attachments": False},
            )
        assert resp.status_code == 503

    def test_public_key_loader_reads_default_pem(self) -> None:
        """The bundled ``pubkey.pem`` loads without needing an env override."""
        from rigpa_knowsys.routers.export import get_constitution_public_key

        key = get_constitution_public_key()
        # cryptography returns an Ed25519PublicKey instance; just check the type
        # via public_bytes since the class is not imported in this scope.
        raw = key.public_bytes(Encoding.Raw, PublicFormat.Raw)
        assert len(raw) == 32  # Ed25519 public key is 32 bytes
