"""Slice 2.11 — Knowsys MCP server acceptance tests.

Four required tests per spec §2.11 line 522-525:

* ``test_search_notes_tool_returns_results`` — valid token + valid input
  returns HTTP 200 with a populated ``results`` list.
* ``test_create_note_tool_persists_note`` — valid token + valid input
  inserts a row that is visible on a follow-up ``search_notes`` call and
  in the DB directly.
* ``test_invalid_token_returns_401`` — a malformed / wrong-audience /
  wrong-scope / missing token every returns HTTP 401 with the
  ``WWW-Authenticate: Bearer`` header.
* ``test_input_schema_validation_rejects_malformed`` — the four tools
  all reject malformed payloads with HTTP 422 (FastAPI's Pydantic
  validation) **before** the handler runs, satisfying the ADR-011a
  "server-side input schema validation" requirement.

Reuses the SQLite in-memory fixture pattern from ``test_para_seed.py``
so the tests never require a live Postgres — Vector/TSVECTOR/Computed
are shimmed to portable equivalents, ``now()`` and ``gen_random_uuid()``
are exposed as SQLite functions.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pgvector.sqlalchemy import Vector
from pydantic import SecretStr
from rigpa.core.database import get_session
from rigpa.core.secrets import SecretSettings, load_secrets
from rigpa.db.base import Base
from rigpa.domains.governance.mcp_tokens.service import mint_mcp_token
from rigpa_knowsys.db import register_models
from rigpa_knowsys.models import Note, NoteTag, NoteTagAssoc
from rigpa_knowsys.models.review import ReviewCard
from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn

from mcp_servers.knowsys.server import (
    KNOWSYS_MCP_AUDIENCE,
    SCOPE_NOTES_READ,
    SCOPE_NOTES_WRITE,
    SCOPE_REVIEW_READ,
    build_knowsys_mcp_app,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


# =========================================================================
# SQLite compatibility shims (mirrors test_para_seed / test_ingest)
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


@pytest.fixture
def secrets() -> SecretSettings:
    """Deterministic secrets — the ``jwt_secret`` mints tokens for tests."""
    return SecretSettings(
        # >=32 bytes to satisfy PyJWT's HS256 InsecureKeyLengthWarning
        # threshold; deterministic so acceptance runs are reproducible.
        jwt_secret=SecretStr("knowsys-mcp-unit-test-secret-value-32b"),
        constitution_ed25519_private_key_pem=SecretStr("not-used-here"),
        litellm_api_key=SecretStr(""),
        mcp_token_salt=SecretStr("salt"),
    )


@pytest_asyncio.fixture
async def mcp_app(
    db_session_factory: async_sessionmaker[AsyncSession],
    secrets: SecretSettings,
) -> AsyncIterator[FastAPI]:
    """Fresh MCP app per test with session + secrets overrides installed.

    ``get_session`` is overridden to yield an in-memory SQLite session so
    the tool handlers never touch the real Postgres URL. ``load_secrets``
    is overridden so the JWT middleware validates against the deterministic
    test secret without requiring an age-encrypted secrets.age file on disk.
    """
    app = build_knowsys_mcp_app()

    async def _override_get_session() -> AsyncIterator[AsyncSession]:
        async with db_session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = _override_get_session
    app.dependency_overrides[load_secrets] = lambda: secrets
    yield app
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(mcp_app: FastAPI) -> AsyncIterator[AsyncClient]:
    """ASGI client bound to the per-test MCP app."""
    transport = ASGITransport(app=mcp_app)
    async with AsyncClient(transport=transport, base_url="http://mcp") as c:
        yield c


def _bearer(secrets: SecretSettings, scope: list[str], *, sub: str = "unit-test") -> dict[str, str]:
    """Mint a Knowsys-audience token with the requested scopes."""
    token = mint_mcp_token(
        sub=sub,
        aud=KNOWSYS_MCP_AUDIENCE,
        scope=scope,
        secrets=secrets,
        ttl_seconds=120,
    )
    return {"Authorization": f"Bearer {token}"}


# =========================================================================
# Required Slice 2.11 tests
# =========================================================================


@pytest.mark.asyncio
async def test_search_notes_tool_returns_results(
    client: AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    secrets: SecretSettings,
) -> None:
    """Valid token + valid input returns HTTP 200 with populated results."""
    # Seed three notes; two should match the query, one should not.
    async with db_session_factory() as session:
        now = datetime.now(UTC)
        session.add_all(
            [
                Note(
                    id=uuid.uuid4(),
                    title="Rigpa architecture notes",
                    body="The kernel exposes plugins via a Protocol.",
                    type="note",
                    para_folder="10-projects",
                    created_at=now,
                    updated_at=now,
                ),
                Note(
                    id=uuid.uuid4(),
                    title="Meeting minutes",
                    body="Discussed kernel plugin lifecycle at length.",
                    type="note",
                    para_folder="00-inbox",
                    created_at=now,
                    updated_at=now,
                ),
                Note(
                    id=uuid.uuid4(),
                    title="Grocery list",
                    body="Milk, eggs, bread.",
                    type="note",
                    para_folder="00-inbox",
                    created_at=now,
                    updated_at=now,
                ),
            ]
        )
        await session.commit()

    r = await client.post(
        "/tools/search_notes",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={"query": "kernel", "top_k": 10},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "results" in body
    # Exactly the two notes mentioning "kernel" come back; grocery list
    # is excluded because neither its title nor body contains the token.
    assert len(body["results"]) == 2
    titles = {hit["title"] for hit in body["results"]}
    assert titles == {"Rigpa architecture notes", "Meeting minutes"}
    # Each hit carries the four documented fields with sensible types.
    for hit in body["results"]:
        assert set(hit.keys()) == {"note_id", "title", "snippet", "score"}
        uuid.UUID(hit["note_id"])  # parses as UUID
        assert isinstance(hit["snippet"], str)
        assert isinstance(hit["score"], float)
        assert 0.0 <= hit["score"] <= 1.0


@pytest.mark.asyncio
async def test_create_note_tool_persists_note(
    client: AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    secrets: SecretSettings,
) -> None:
    """Valid token + valid input inserts a row visible in the DB and via search."""
    r = await client.post(
        "/tools/create_note",
        headers=_bearer(secrets, [SCOPE_NOTES_WRITE]),
        json={
            "title": "MCP smoke test note",
            "body": "Body created via the Knowsys MCP tool surface.",
            "para_folder": "00-inbox",
            "tags": ["mcp", "slice-2.11"],
        },
    )
    assert r.status_code == 200, r.text
    note_id_str = r.json()["note_id"]
    note_id = uuid.UUID(note_id_str)

    # DB assertion: the row exists with the exact fields we sent.
    async with db_session_factory() as session:
        note = (
            await session.execute(select(Note).where(Note.id == note_id))
        ).scalar_one()
        assert note.title == "MCP smoke test note"
        assert note.body == "Body created via the Knowsys MCP tool surface."
        assert note.para_folder == "00-inbox"
        assert note.type == "note"
        assert note.deleted_at is None

        # Both tag rows exist and are joined to this note.
        tag_names = list(
            (
                await session.execute(
                    select(NoteTag.name)
                    .join(NoteTagAssoc, NoteTagAssoc.tag_id == NoteTag.id)
                    .where(NoteTagAssoc.note_id == note_id)
                    .order_by(NoteTag.name)
                )
            ).scalars()
        )
        assert tag_names == ["mcp", "slice-2.11"]

    # And the note is discoverable through the search tool round-trip.
    r2 = await client.post(
        "/tools/search_notes",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={"query": "smoke", "top_k": 5},
    )
    assert r2.status_code == 200
    hits = r2.json()["results"]
    assert any(h["note_id"] == note_id_str for h in hits)


@pytest.mark.asyncio
async def test_invalid_token_returns_401(
    client: AsyncClient,
    secrets: SecretSettings,
) -> None:
    """Every JWT-failure mode returns HTTP 401 with the Bearer challenge."""
    # 1. Missing Authorization header.
    r = await client.post(
        "/tools/search_notes", json={"query": "x", "top_k": 1}
    )
    assert r.status_code == 401
    assert r.headers.get("WWW-Authenticate") == "Bearer"

    # 2. Non-bearer scheme.
    r = await client.post(
        "/tools/search_notes",
        headers={"Authorization": "Basic Zm9vOmJhcg=="},
        json={"query": "x", "top_k": 1},
    )
    assert r.status_code == 401

    # 3. Structurally malformed token.
    r = await client.post(
        "/tools/search_notes",
        headers={"Authorization": "Bearer not-a-jwt-at-all"},
        json={"query": "x", "top_k": 1},
    )
    assert r.status_code == 401

    # 4. Wrong audience — token minted for a different MCP server.
    wrong_aud = mint_mcp_token(
        sub="u",
        aud="rigpa-magi-mcp",  # not KNOWSYS
        scope=[SCOPE_NOTES_READ],
        secrets=secrets,
        ttl_seconds=60,
    )
    r = await client.post(
        "/tools/search_notes",
        headers={"Authorization": f"Bearer {wrong_aud}"},
        json={"query": "x", "top_k": 1},
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "invalid_audience"

    # 5. Correct audience but missing scope (read scope, calling a write tool).
    r = await client.post(
        "/tools/create_note",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={
            "title": "should not persist",
            "body": "",
            "para_folder": "00-inbox",
            "tags": [],
        },
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "insufficient_scope"

    # 6. Expired token — mint with an already-past exp by using a tiny ttl
    #    and manually adjusting the current time is fragile; instead we
    #    verify PyJWT's expiry check by minting a token then decoding with
    #    a very small clock skew. Simpler: verify the middleware surfaces
    #    ``expired`` when the token is expired at decode time.
    import jwt as _jwt
    from rigpa.domains.governance.mcp_tokens.service import ISSUER, JWT_ALGORITHM

    now_ts = int(datetime.now(UTC).timestamp())
    expired_payload = {
        "iss": ISSUER,
        "sub": "u",
        "aud": KNOWSYS_MCP_AUDIENCE,
        "scope": SCOPE_NOTES_READ,
        "iat": now_ts - 3600,
        "exp": now_ts - 60,  # already expired
        "jti": str(uuid.uuid4()),
    }
    expired = _jwt.encode(
        expired_payload,
        secrets.jwt_secret.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )
    r = await client.post(
        "/tools/search_notes",
        headers={"Authorization": f"Bearer {expired}"},
        json={"query": "x", "top_k": 1},
    )
    assert r.status_code == 401
    assert r.json()["detail"] == "expired"


@pytest.mark.asyncio
async def test_input_schema_validation_rejects_malformed(
    client: AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    secrets: SecretSettings,
) -> None:
    """All four tools reject malformed payloads with HTTP 422 before running."""
    # ---- search_notes: missing required field, out-of-range top_k -----
    r = await client.post(
        "/tools/search_notes",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={"top_k": 5},  # missing "query"
    )
    assert r.status_code == 422

    r = await client.post(
        "/tools/search_notes",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={"query": "hello", "top_k": 999},  # exceeds ge/le bounds
    )
    assert r.status_code == 422

    r = await client.post(
        "/tools/search_notes",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={"query": "", "top_k": 5},  # empty string violates min_length
    )
    assert r.status_code == 422

    # Extra fields must be rejected (extra="forbid" on the input schema).
    r = await client.post(
        "/tools/search_notes",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={"query": "hello", "top_k": 5, "rogue_field": True},
    )
    assert r.status_code == 422

    # ---- create_note: missing required "title", extra field ----------
    r = await client.post(
        "/tools/create_note",
        headers=_bearer(secrets, [SCOPE_NOTES_WRITE]),
        json={"body": "orphan body"},  # missing "title"
    )
    assert r.status_code == 422

    r = await client.post(
        "/tools/create_note",
        headers=_bearer(secrets, [SCOPE_NOTES_WRITE]),
        json={"title": "ok", "unknown": "bad"},
    )
    assert r.status_code == 422

    # ---- get_review_queue: rejects any unknown field despite empty schema
    r = await client.post(
        "/tools/get_review_queue",
        headers=_bearer(secrets, [SCOPE_REVIEW_READ]),
        json={"anything": 1},
    )
    assert r.status_code == 422

    # ---- list_tags: wrong types on optional prefix --------------------
    r = await client.post(
        "/tools/list_tags",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={"prefix": ["not", "a", "string"]},
    )
    assert r.status_code == 422

    # Sanity: after every 422 above, no rows were created. If schema
    # validation runs *after* the handler this assertion catches the
    # regression immediately.
    async with db_session_factory() as session:
        count = (await session.execute(select(Note))).scalars().all()
        assert count == []


# =========================================================================
# Supplementary happy-path coverage for the two tools not exercised above.
# Not counted against the four required tests; kept close so the suite
# gives an actionable failure surface if the review-queue or tag path
# regresses.
# =========================================================================


@pytest.mark.asyncio
async def test_get_review_queue_returns_due_cards(
    client: AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    secrets: SecretSettings,
) -> None:
    """Cards due today or earlier come back; future-due cards are excluded."""
    today = date.today()
    async with db_session_factory() as session:
        now = datetime.now(UTC)
        note_id = uuid.uuid4()
        session.add(
            Note(
                id=note_id,
                title="parent",
                body="",
                type="note",
                para_folder="00-inbox",
                created_at=now,
                updated_at=now,
            )
        )
        session.add_all(
            [
                ReviewCard(
                    id=uuid.uuid4(),
                    note_id=note_id,
                    front="Q1",
                    back="A1",
                    stability=1.5,
                    difficulty=5.0,
                    scheduled_days=1,
                    reps=1,
                    lapses=0,
                    state="REVIEW",
                    due_date=today,
                    created_at=now,
                ),
                ReviewCard(
                    id=uuid.uuid4(),
                    note_id=note_id,
                    front="Q2",
                    back="A2",
                    stability=0.5,
                    difficulty=8.0,
                    scheduled_days=0,
                    reps=0,
                    lapses=0,
                    state="NEW",
                    due_date=today - timedelta(days=2),
                    created_at=now,
                ),
                ReviewCard(
                    id=uuid.uuid4(),
                    note_id=note_id,
                    front="Q3-future",
                    back="A3",
                    stability=10.0,
                    difficulty=3.0,
                    scheduled_days=7,
                    reps=3,
                    lapses=0,
                    state="REVIEW",
                    due_date=today + timedelta(days=7),
                    created_at=now,
                ),
            ]
        )
        await session.commit()

    r = await client.post(
        "/tools/get_review_queue",
        headers=_bearer(secrets, [SCOPE_REVIEW_READ]),
        json={},
    )
    assert r.status_code == 200, r.text
    cards = r.json()["cards"]
    assert len(cards) == 2
    fronts = [c["front"] for c in cards]
    # Overdue card comes first (asc by due_date).
    assert fronts == ["Q2", "Q1"]


@pytest.mark.asyncio
async def test_list_tags_filters_by_prefix(
    client: AsyncClient,
    db_session_factory: async_sessionmaker[AsyncSession],
    secrets: SecretSettings,
) -> None:
    """Prefix match is case-insensitive and returns sorted, distinct names."""
    async with db_session_factory() as session:
        now = datetime.now(UTC)
        session.add_all(
            [
                NoteTag(id=uuid.uuid4(), name="python", created_at=now),
                NoteTag(id=uuid.uuid4(), name="Pytorch", created_at=now),
                NoteTag(id=uuid.uuid4(), name="rust", created_at=now),
                NoteTag(id=uuid.uuid4(), name="proto", created_at=now),
            ]
        )
        await session.commit()

    r = await client.post(
        "/tools/list_tags",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={"prefix": "py"},
    )
    assert r.status_code == 200
    # Case-insensitive prefix + sorted ascending (SQLite's default sort
    # puts uppercase before lowercase — the tool lowercases the prefix
    # for matching but preserves the stored casing on output).
    assert r.json()["tags"] == ["Pytorch", "python"]

    # Empty prefix returns every tag.
    r = await client.post(
        "/tools/list_tags",
        headers=_bearer(secrets, [SCOPE_NOTES_READ]),
        json={"prefix": ""},
    )
    assert r.status_code == 200
    assert r.json()["tags"] == ["Pytorch", "proto", "python", "rust"]


@pytest.mark.asyncio
async def test_plugin_satisfies_has_mcp_server_protocol() -> None:
    """``KnowsysPlugin`` conforms to the ``HasMCPServer`` Protocol.

    Belt-and-braces check that the plugin.py wiring actually exposes
    ``get_mcp_server()`` — an ``isinstance`` check against the runtime-
    checkable Protocol catches accidental method-name typos that the
    unit tests above would otherwise hide behind the FastAPI TestClient.
    """
    from rigpa.core.plugins import HasMCPServer
    from rigpa_knowsys.plugin import KnowsysPlugin

    plugin = KnowsysPlugin()
    assert isinstance(plugin, HasMCPServer)

    app = plugin.get_mcp_server()
    assert isinstance(app, FastAPI)
    # Second call returns the same cached instance.
    assert plugin.get_mcp_server() is app
