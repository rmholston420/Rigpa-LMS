"""Phase 1 Group C — Slice 1.C1 SQLite-backed migration round-trip smoke test.

The full acceptance gate (TimescaleDB + pgvector extensions, ``uv run alembic
upgrade head && downgrade base && upgrade head`` against a live Postgres
container) runs on Colossus, where Postgres is available. Here in the sandbox
we settle for a *dialect-portable* round-trip against SQLite to catch the
common breakages early:

* the migration file parses,
* ``upgrade()`` creates all six tables without errors,
* ``downgrade()`` drops them cleanly,
* a second ``upgrade()`` succeeds (no leaked indexes / constraints).

The migration's extension calls are skipped automatically because they are
gated behind ``bind.dialect.name == "postgresql"``.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import create_engine, inspect

from alembic.migration import MigrationContext
from alembic.operations import Operations

_MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "rigpa"
    / "db"
    / "migrations"
    / "versions"
    / "0001_kernel_bootstrap.py"
)

KERNEL_TABLES = {
    "intentions",
    "resources",
    "events_outbox",
    "event_subscriptions",
    "axioms",
    "secrets_meta",
}


def _load_migration_module():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        "_test_kernel_bootstrap_roundtrip", _MIGRATION_PATH
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.phase1
class TestKernelBootstrapRoundtripSqlite:
    """Dialect-portable smoke test of upgrade -> downgrade -> upgrade."""

    def test_upgrade_creates_all_six_tables(self) -> None:
        mod = _load_migration_module()
        engine = create_engine("sqlite+pysqlite:///:memory:")
        with engine.connect() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
                present = set(sa.inspect(conn).get_table_names())
        assert KERNEL_TABLES <= present, f"missing: {KERNEL_TABLES - present}"

    def test_roundtrip_upgrade_downgrade_upgrade(self) -> None:
        mod = _load_migration_module()
        # Use a *single* connection for the whole round-trip: SQLite
        # in-memory state lives per-connection, so opening multiple
        # ``engine.begin()`` blocks would reset the DB between phases.
        engine = create_engine("sqlite+pysqlite:///:memory:")
        with engine.connect() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
                after_first_up = set(inspect(conn).get_table_names())

                mod.downgrade()
                after_down = set(inspect(conn).get_table_names())

                mod.upgrade()
                after_second_up = set(inspect(conn).get_table_names())

        assert KERNEL_TABLES <= after_first_up, (
            f"first upgrade missed: {KERNEL_TABLES - after_first_up}"
        )
        assert KERNEL_TABLES.isdisjoint(after_down), (
            "downgrade left kernel tables behind: "
            f"{KERNEL_TABLES & after_down}"
        )
        assert KERNEL_TABLES <= after_second_up, (
            f"second upgrade missed: {KERNEL_TABLES - after_second_up}"
        )
