"""Slice 2.6 \u2014 Wikilink watcher and backlink graph acceptance tests.

Six required tests per spec line 382\u2013387:

* ``test_wikilink_regex_matches_canonical_patterns``
* ``test_wikilink_regex_rejects_malformed``
* ``test_watcher_creates_link_on_file_write``
* ``test_broken_link_stored_with_is_broken_true``
* ``test_broken_link_resolved_on_target_creation``
* ``test_backlinks_endpoint_returns_correct_sources``

Plus supplementary tests covering:

* :class:`NoopGraphClient` conforms to the :class:`GraphClient` Protocol.
* ``resync_note_links`` emits one ``knowsys.note.linked`` event per link.
* ``resync_note_links`` is idempotent (running it twice on the same body
  yields the same row count and no orphaned rows).
* ``resync_note_links`` writes a ``LINKS_TO`` edge into the graph client
  for every resolved link, and none for broken links.
* The backlinks router returns an empty list for an unknown note id
  (never 404 \u2014 ADR-007 forbids cross-plugin FK checks).
* ``process_vault_event`` no-ops on non-``.md`` and missing paths.

The SQLite compatibility shims mirror :mod:`test_retrieval` \u2014 TSVECTOR
compiles to TEXT, ``Vector`` compiles to TEXT, ``Computed`` clauses are
stripped so ``notes.body_tsv`` is a regular nullable column.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pgvector.sqlalchemy import Vector
from rigpa.core.database import get_session
from rigpa.core.events import get_event_bus
from rigpa.db.base import Base
from rigpa_knowsys.db import register_models
from rigpa_knowsys.models import Note, NoteLink
from rigpa_knowsys.routers.graph import router as graph_router
from rigpa_knowsys.services.events import NOTE_LINKED_TOPIC
from rigpa_knowsys.services.graph_protocol import GraphClient, NoopGraphClient
from rigpa_knowsys.services.graph_service import (
    get_backlinks,
    resolve_broken_links_for_note,
    resync_note_links,
)
from rigpa_knowsys.services.wikilink_extractor import (
    WIKILINK_PATTERN,
    extract_wikilinks,
    normalise_target,
)
from rigpa_knowsys.watcher import process_vault_event
from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn

# =========================================================================
# SQLite compatibility shims (mirror test_retrieval / test_ingest)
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
def graph_client() -> NoopGraphClient:
    return NoopGraphClient()


@pytest_asyncio.fixture
async def collect_events():
    """Subscribe to knowsys.note.linked and collect payloads for assertions.

    Cleans up the subscription after the test to keep the shared bus tidy
    between tests.
    """
    bus = get_event_bus()
    captured: list[tuple[str, object]] = []

    async def handler(topic: str, payload: object) -> None:
        captured.append((topic, payload))

    bus.subscribe(NOTE_LINKED_TOPIC, handler)
    try:
        yield captured
    finally:
        bus.unsubscribe(NOTE_LINKED_TOPIC, handler)


@pytest_asyncio.fixture
async def client(test_engine) -> AsyncIterator[AsyncClient]:
    """FastAPI app exposing the graph router only, wired to SQLite."""
    app = FastAPI()
    app.include_router(graph_router, prefix="/api/v1/knowsys")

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


# =========================================================================
# Required Slice 2.6 tests (§7 line 382-387)
# =========================================================================


class TestSlice26Required:
    """The six tests named in the Slice 2.6 spec."""

    def test_wikilink_regex_matches_canonical_patterns(self) -> None:
        """Regex covers the four canonical wikilink shapes."""
        cases = [
            ("[[Simple]]", "Simple", "Simple"),
            ("[[Meditation Notes]]", "Meditation Notes", "Meditation Notes"),
            ("[[Notes|display alias]]", "Notes", "display alias"),
            ("prefix [[Alpha]] middle [[Beta|B]] tail", "Alpha", "Alpha"),
        ]
        for body, expected_target, expected_anchor in cases:
            hits = extract_wikilinks(body)
            assert hits, f"regex missed a canonical pattern in {body!r}"
            assert hits[0].raw_target == expected_target
            assert hits[0].anchor_text == expected_anchor

        # Compound case: two links in one body, both extracted, order preserved.
        multi = extract_wikilinks("prefix [[Alpha]] middle [[Beta|B]] tail")
        assert [w.raw_target for w in multi] == ["Alpha", "Beta"]
        assert [w.anchor_text for w in multi] == ["Alpha", "B"]

    def test_wikilink_regex_rejects_malformed(self) -> None:
        """Malformed patterns must not produce a Wikilink."""
        malformed = [
            "[single brackets]",
            "[[unclosed",
            "unopened]]",
            "[[]]",
            "[[ | display]]",
            "just prose with no brackets at all",
            "",
        ]
        for body in malformed:
            hits = extract_wikilinks(body)
            assert hits == [], f"regex accepted a malformed pattern: {body!r}"

        # ``[[a[[b]]]]`` is intentionally strange: the regex will match the
        # inner ``[[b]]`` (a legal wikilink) but MUST NOT match the outer
        # ``[[a[[b]]]]`` shape. We assert exactly one hit, and it is ``b``.
        nested_hits = extract_wikilinks("[[a[[b]]]]")
        assert len(nested_hits) == 1
        assert nested_hits[0].raw_target == "b"

    @pytest.mark.asyncio
    async def test_watcher_creates_link_on_file_write(
        self,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
        tmp_path: Path,
        collect_events: list[tuple[str, object]],
    ) -> None:
        """Vault event on a note with a resolvable ``[[wikilink]]`` writes a row."""
        source = Note(title="Source", body="See [[Target Note]] for details.")
        target = Note(title="Target Note", body="I am the target.")
        db_session.add_all([source, target])
        await db_session.commit()
        await db_session.refresh(source)
        await db_session.refresh(target)

        file_path = tmp_path / "source.md"
        file_path.write_text(source.body, encoding="utf-8")

        async def resolver(_s: AsyncSession, _p: Path) -> uuid.UUID:
            return source.id

        await process_vault_event(
            file_path,
            session=db_session,
            graph_client=graph_client,
            resolve_note_id=resolver,
        )
        await db_session.commit()

        rows = (
            (await db_session.execute(select(NoteLink).where(NoteLink.source_note_id == source.id)))
            .scalars()
            .all()
        )
        assert len(rows) == 1
        assert rows[0].target_note_id == target.id
        assert rows[0].is_broken is False
        assert rows[0].anchor_text == "Target Note"
        # KuzuDB edge was written for the resolved link.
        assert any(
            edge[0] == str(source.id) and edge[1] == str(target.id) and edge[2] == "LINKS_TO"
            for edge in graph_client.edges
        )
        # One event was emitted for the resolved link.
        assert any(topic == NOTE_LINKED_TOPIC for topic, _ in collect_events)

    @pytest.mark.asyncio
    async def test_broken_link_stored_with_is_broken_true(
        self,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
    ) -> None:
        """Wikilink to a nonexistent title is persisted with ``is_broken=True``."""
        source = Note(title="Source", body="Link to [[Nowhere Yet]] here.")
        db_session.add(source)
        await db_session.commit()
        await db_session.refresh(source)

        result = await resync_note_links(
            db_session,
            source_note_id=source.id,
            body=source.body,
            graph_client=graph_client,
            emit_events=False,
        )
        await db_session.commit()

        assert result.links_written == 1
        assert result.broken_count == 1

        row = (
            await db_session.execute(select(NoteLink).where(NoteLink.source_note_id == source.id))
        ).scalar_one()
        assert row.is_broken is True
        assert row.target_note_id is None
        assert row.raw_target == "Nowhere Yet"
        # No KuzuDB edge for broken links (nothing to point at).
        assert graph_client.edges == []

    @pytest.mark.asyncio
    async def test_broken_link_resolved_on_target_creation(
        self,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
        collect_events: list[tuple[str, object]],
    ) -> None:
        """Creating the target flips ``is_broken`` to False and re-emits event."""
        source = Note(title="Source", body="Waiting on [[Late Bloomer]].")
        db_session.add(source)
        await db_session.commit()
        await db_session.refresh(source)

        await resync_note_links(
            db_session,
            source_note_id=source.id,
            body=source.body,
            graph_client=graph_client,
            emit_events=False,
        )
        await db_session.commit()

        # Now create the target with the matching title.
        target = Note(title="Late Bloomer", body="I arrived.")
        db_session.add(target)
        await db_session.commit()
        await db_session.refresh(target)

        resolved = await resolve_broken_links_for_note(
            db_session,
            note_id=target.id,
            title=target.title,
            graph_client=graph_client,
        )
        await db_session.commit()

        assert len(resolved) == 1
        assert resolved[0].source_note_id == source.id
        assert resolved[0].target_note_id == target.id
        assert resolved[0].is_broken is False

        row = (
            await db_session.execute(select(NoteLink).where(NoteLink.source_note_id == source.id))
        ).scalar_one()
        assert row.is_broken is False
        assert row.target_note_id == target.id

        # A knowsys.note.linked event was published on resolution.
        assert any(topic == NOTE_LINKED_TOPIC for topic, _ in collect_events)

    @pytest.mark.asyncio
    async def test_backlinks_endpoint_returns_correct_sources(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
    ) -> None:
        """``GET /graph/{note_id}/backlinks`` returns the source_note_ids."""
        target = Note(title="Central Hub", body="I am the target of many links.")
        source_a = Note(title="Source A", body="See [[Central Hub]].")
        source_b = Note(title="Source B", body="Also [[Central Hub|the hub]].")
        db_session.add_all([target, source_a, source_b])
        await db_session.commit()
        for n in (target, source_a, source_b):
            await db_session.refresh(n)

        for src in (source_a, source_b):
            await resync_note_links(
                db_session,
                source_note_id=src.id,
                body=src.body,
                graph_client=graph_client,
                emit_events=False,
            )
        await db_session.commit()

        resp = await client.get(f"/api/v1/knowsys/graph/{target.id}/backlinks")
        assert resp.status_code == 200
        body = resp.json()
        assert body["count"] == 2
        returned_sources = {b["source_note_id"] for b in body["backlinks"]}
        assert returned_sources == {str(source_a.id), str(source_b.id)}


# =========================================================================
# Supplementary tests
# =========================================================================


class TestWikilinkExtractor:
    """Deeper coverage of the extractor."""

    def test_binding_regex_is_the_adr035_pattern(self) -> None:
        """The regex string in code matches the ADR-035 published pattern."""
        assert WIKILINK_PATTERN == r"\[\[([^\[\]|]+)(?:\|[^\[\]]+)?\]\]"

    def test_normalise_target_is_case_and_whitespace_insensitive(self) -> None:
        assert normalise_target("Meditation Notes") == normalise_target("meditation notes")
        assert normalise_target("  A   B  ") == normalise_target("a b")

    def test_span_covers_the_full_brackets(self) -> None:
        hits = extract_wikilinks("prefix [[Alpha]] tail")
        assert len(hits) == 1
        start, end = hits[0].span
        assert "prefix [[Alpha]] tail"[start:end] == "[[Alpha]]"

    def test_alias_stripped_of_whitespace(self) -> None:
        hits = extract_wikilinks("[[Target|  My Alias  ]]")
        assert hits[0].anchor_text == "My Alias"


class TestGraphProtocolConformance:
    """Confirm the noop stub satisfies the local Protocol."""

    def test_noop_satisfies_protocol(self) -> None:
        client = NoopGraphClient()
        assert isinstance(client, GraphClient)

    def test_noop_add_edge_records_state(self) -> None:
        client = NoopGraphClient()
        client.add_edge("a", "b", "LINKS_TO", {"k": "v"})
        assert client.edges == [("a", "b", "LINKS_TO", {"k": "v"})]

    def test_noop_is_healthy(self) -> None:
        assert NoopGraphClient().is_healthy() is True


class TestResyncSemantics:
    """Non-required behavioural tests around resync_note_links."""

    @pytest.mark.asyncio
    async def test_resync_is_idempotent(
        self,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
    ) -> None:
        """Running resync twice yields the same row count with no orphans."""
        source = Note(title="Source", body="Two links: [[A]] and [[B]].")
        db_session.add(source)
        await db_session.commit()
        await db_session.refresh(source)

        for _ in range(2):
            await resync_note_links(
                db_session,
                source_note_id=source.id,
                body=source.body,
                graph_client=graph_client,
                emit_events=False,
            )
            await db_session.commit()

        rows = (
            (await db_session.execute(select(NoteLink).where(NoteLink.source_note_id == source.id)))
            .scalars()
            .all()
        )
        assert len(rows) == 2

    @pytest.mark.asyncio
    async def test_resync_emits_one_event_per_link(
        self,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
        collect_events: list[tuple[str, object]],
    ) -> None:
        """One ``knowsys.note.linked`` event per extracted wikilink."""
        source = Note(title="Source", body="Three links: [[X]] [[Y]] [[Z]].")
        db_session.add(source)
        await db_session.commit()
        await db_session.refresh(source)

        before = len(collect_events)
        await resync_note_links(
            db_session,
            source_note_id=source.id,
            body=source.body,
            graph_client=graph_client,
        )
        await db_session.commit()
        emitted = [c for c in collect_events[before:] if c[0] == NOTE_LINKED_TOPIC]
        assert len(emitted) == 3

    @pytest.mark.asyncio
    async def test_get_backlinks_returns_empty_for_unknown_note(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Unknown ``note_id`` \u2192 empty list, never an exception."""
        result = await get_backlinks(db_session, note_id=uuid.uuid4())
        assert result == []


class TestWatcher:
    """Edge cases for ``process_vault_event``."""

    @pytest.mark.asyncio
    async def test_noop_on_non_markdown_extension(
        self,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
        tmp_path: Path,
    ) -> None:
        path = tmp_path / "not-a-note.txt"
        path.write_text("[[Should be ignored]]", encoding="utf-8")

        async def resolver(_s: AsyncSession, _p: Path) -> uuid.UUID:
            # Should never be called \u2014 non-.md files short-circuit.
            raise AssertionError("resolver invoked on non-md file")

        await process_vault_event(
            path,
            session=db_session,
            graph_client=graph_client,
            resolve_note_id=resolver,
        )
        # No writes; the assertion above already covers behaviour, but be
        # explicit that no NoteLink rows were created.
        rows = (await db_session.execute(select(NoteLink))).scalars().all()
        assert rows == []

    @pytest.mark.asyncio
    async def test_noop_on_missing_path(
        self,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
        tmp_path: Path,
    ) -> None:
        path = tmp_path / "never-created.md"

        async def resolver(_s: AsyncSession, _p: Path) -> uuid.UUID:
            raise AssertionError("resolver invoked for missing path")

        await process_vault_event(
            path,
            session=db_session,
            graph_client=graph_client,
            resolve_note_id=resolver,
        )
        # No exception, no rows.
        rows = (await db_session.execute(select(NoteLink))).scalars().all()
        assert rows == []

    @pytest.mark.asyncio
    async def test_noop_when_resolver_returns_none(
        self,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
        tmp_path: Path,
    ) -> None:
        path = tmp_path / "orphan.md"
        path.write_text("Some [[Wikilink]] body", encoding="utf-8")

        async def resolver(_s: AsyncSession, _p: Path) -> None:
            return None

        await process_vault_event(
            path,
            session=db_session,
            graph_client=graph_client,
            resolve_note_id=resolver,
        )
        rows = (await db_session.execute(select(NoteLink))).scalars().all()
        assert rows == []


class TestBacklinksRouter:
    """HTTP surface coverage beyond the required 'correct sources' case."""

    @pytest.mark.asyncio
    async def test_unknown_note_returns_empty_list_not_404(
        self,
        client: AsyncClient,
    ) -> None:
        resp = await client.get(f"/api/v1/knowsys/graph/{uuid.uuid4()}/backlinks")
        assert resp.status_code == 200
        assert resp.json()["count"] == 0
        assert resp.json()["backlinks"] == []

    @pytest.mark.asyncio
    async def test_response_envelope_shape(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        graph_client: NoopGraphClient,
    ) -> None:
        target = Note(title="Alpha", body="I am alpha.")
        source = Note(title="Beta", body="Refers to [[Alpha]].")
        db_session.add_all([target, source])
        await db_session.commit()
        for n in (target, source):
            await db_session.refresh(n)

        await resync_note_links(
            db_session,
            source_note_id=source.id,
            body=source.body,
            graph_client=graph_client,
            emit_events=False,
        )
        await db_session.commit()

        resp = await client.get(f"/api/v1/knowsys/graph/{target.id}/backlinks")
        assert resp.status_code == 200
        body = resp.json()
        assert set(body) == {"note_id", "backlinks", "count"}
        assert body["count"] == 1
        entry = body["backlinks"][0]
        assert set(entry) == {"source_note_id", "anchor_text", "raw_target", "is_broken"}
        assert entry["is_broken"] is False
