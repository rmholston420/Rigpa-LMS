"""Slice 2.10 — PARA folder seed migration acceptance tests.

Three required tests per Slice 2.10 spec (line 494-496):

* ``test_para_folders_created_in_db`` — 6 folder ``Note`` rows created with
  ``type='folder'`` and matching ``para_folder`` slugs.
* ``test_para_vault_dirs_created_on_filesystem`` — 6 directories exist under
  ``settings.vault_path`` after the seed runs.
* ``test_seed_is_idempotent`` — running the seed twice does not duplicate
  DB rows or raise on pre-existing directories.

Reuses the SQLite-in-memory fixture pattern established by Slice 2.4's
``test_ingest.py``: pgvector/TSVECTOR compiled to portable types, Postgres
``now()`` / ``gen_random_uuid()`` shimmed via Python functions.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

import pytest
import pytest_asyncio
from pgvector.sqlalchemy import Vector
from rigpa.db.base import Base
from rigpa_knowsys.db import register_models
from rigpa_knowsys.models import Note
from rigpa_knowsys.services.vault_init import PARA_FOLDERS, seed_para_folders
from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn

# =========================================================================
# SQLite compatibility shims (mirrors test_ingest.py — Postgres-only types
# rendered as portable equivalents so ``create_all`` succeeds on SQLite).
# =========================================================================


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
async def db_session(test_engine) -> AsyncIterator[AsyncSession]:
    """Yield an async session bound to the per-test engine."""
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest.fixture
def vault_path(tmp_path: Path) -> Path:
    """Isolated vault root per test so filesystem side effects don't leak."""
    return tmp_path / "vault"


# =========================================================================
# Required Slice 2.10 tests
# =========================================================================


@pytest.mark.asyncio
async def test_para_folders_created_in_db(db_session: AsyncSession, vault_path: Path) -> None:
    """After seeding, 6 folder Notes exist with the canonical PARA slugs."""
    await seed_para_folders(db_session, vault_path)

    result = await db_session.execute(
        select(Note).where(Note.type == "folder").order_by(Note.para_folder)
    )
    folders = list(result.scalars())

    assert len(folders) == len(PARA_FOLDERS) == 6
    assert {n.para_folder for n in folders} == set(PARA_FOLDERS)
    # Every folder note must be marked ``type='folder'`` — this is what
    # downstream views (backlink graph, vault tree) filter on.
    assert all(n.type == "folder" for n in folders)
    # Titles must be non-empty so the UI has something to render.
    assert all(n.title for n in folders)


@pytest.mark.asyncio
async def test_para_vault_dirs_created_on_filesystem(
    db_session: AsyncSession, vault_path: Path
) -> None:
    """After seeding, 6 directories exist under ``vault_path`` on disk."""
    # Sanity: the vault root does not exist before the seed runs. This
    # confirms ``seed_para_folders`` is responsible for creating it, not
    # a stray fixture.
    assert not vault_path.exists()

    await seed_para_folders(db_session, vault_path)

    assert vault_path.is_dir()
    for slug in PARA_FOLDERS:
        folder = vault_path / slug
        assert folder.is_dir(), f"expected PARA folder {folder} to exist"


@pytest.mark.asyncio
async def test_seed_is_idempotent(db_session: AsyncSession, vault_path: Path) -> None:
    """A second seed run must be a no-op: no duplicate rows, no exceptions."""
    # First run creates everything.
    first = await seed_para_folders(db_session, vault_path)
    first_ids = [n.id for n in first]

    # Second run on the same session + vault must not raise (mkdir exist_ok
    # handles the filesystem side; existence query handles the DB side).
    second = await seed_para_folders(db_session, vault_path)
    second_ids = [n.id for n in second]

    # Same Note IDs come back on the second call — proving the query path
    # returned the pre-existing rows rather than inserting new ones.
    assert first_ids == second_ids

    # And the DB really only has 6 folder rows total.
    result = await db_session.execute(select(Note).where(Note.type == "folder"))
    assert len(list(result.scalars())) == 6

    # Filesystem side survived unchanged.
    for slug in PARA_FOLDERS:
        assert (vault_path / slug).is_dir()
