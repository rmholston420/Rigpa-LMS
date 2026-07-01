"""Slice 2.3 — Knowsys ``knowsys_a001_initial`` migration acceptance tests.

The full acceptance gate (Postgres + pgvector + HNSW/GIN indexes,
``alembic upgrade head && downgrade base && upgrade head`` against a live
container) runs on Colossus. Here in CI we settle for a dialect-portable
round-trip against SQLite plus static-analysis lints of the migration
file itself:

* ``test_upgrade_creates_all_tables`` — ``upgrade()`` builds every table
  named in Phase 2 §5.
* ``test_downgrade_removes_all_tables`` — ``downgrade()`` returns the DB
  to an empty state.
* ``test_no_cross_plugin_fk_in_migration`` — AST scan asserts every
  ``ForeignKey`` / ``ForeignKeyConstraint`` in the migration references
  a table inside the ``notes*`` namespace (ADR-007).
* ``test_pgvector_column_dimension_768`` — the migration declares a
  literal ``vector(768)`` column so the pgvector dimension matches
  bge-base-en-v1.5 (ADR-036).

The Postgres-only DDL (``CREATE EXTENSION vector``, HNSW, GIN, tsvector
generated column, partial indexes, ``created_at DESC`` indexes) is
guarded by ``_is_postgres()`` inside the migration, so it's a silent
no-op on SQLite. That keeps this test dialect-portable while the
production gate stays on Colossus.
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect

_MIGRATION_PATH = (
    Path(__file__).resolve().parents[1] / "migrations" / "versions" / "knowsys_a001_initial.py"
)

KNOWSYS_TABLES: frozenset[str] = frozenset(
    {
        "notes",
        "notes_embeddings",
        "notes_links",
        "notes_attachments",
        "notes_ingest_jobs",
        "notes_tags",
        "notes_tag_associations",
        "notes_review_cards",
        "notes_saved_queries",
        "notes_export_envelopes",
    }
)


def _load_migration_module():  # type: ignore[no-untyped-def]
    """Load ``knowsys_a001_initial.py`` as a fresh module under a test-only name."""
    spec = importlib.util.spec_from_file_location("_test_knowsys_a001_initial", _MIGRATION_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# =========================================================================
# Required Slice 2.3 tests
# =========================================================================


class TestKnowsysMigrationRoundtrip:
    """Dialect-portable smoke test of upgrade / downgrade against SQLite."""

    def test_upgrade_creates_all_tables(self) -> None:
        """``upgrade()`` populates every §5 table."""
        mod = _load_migration_module()
        engine = create_engine("sqlite+pysqlite:///:memory:")
        with engine.connect() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
                present = set(sa.inspect(conn).get_table_names())
        missing = KNOWSYS_TABLES - present
        assert not missing, f"upgrade missed: {sorted(missing)}"

    def test_downgrade_removes_all_tables(self) -> None:
        """``downgrade()`` reverses ``upgrade()`` — no orphaned tables."""
        mod = _load_migration_module()
        # SQLite in-memory state is per-connection; a single connection
        # must span upgrade/downgrade or the DB resets between phases.
        engine = create_engine("sqlite+pysqlite:///:memory:")
        with engine.connect() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
                after_up = set(inspect(conn).get_table_names())

                mod.downgrade()
                after_down = set(inspect(conn).get_table_names())
        assert after_up >= KNOWSYS_TABLES, f"upgrade missed: {sorted(KNOWSYS_TABLES - after_up)}"
        leaked = KNOWSYS_TABLES & after_down
        assert not leaked, f"downgrade left tables behind: {sorted(leaked)}"


class TestKnowsysMigrationStatic:
    """Static-analysis lints of the migration source file."""

    def test_no_cross_plugin_fk_in_migration(self) -> None:
        """Every ``ForeignKey`` target must be a table in the knowsys namespace.

        ADR-007 forbids cross-plugin FKs. This test scans the migration
        source AST for ``sa.ForeignKey(...)``, ``ForeignKey(...)``, and
        ``ForeignKeyConstraint(...)`` calls, extracts the first string
        argument (the referenced ``"table.column"``), and asserts the
        table name starts with ``notes`` — i.e. lives inside this plugin.
        """
        source = _MIGRATION_PATH.read_text()
        tree = ast.parse(source)

        fk_call_names = {"ForeignKey", "ForeignKeyConstraint"}
        violations: list[str] = []

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            # Match ForeignKey(...) or sa.ForeignKey(...) or op.ForeignKey(...).
            func = node.func
            name: str | None = None
            if isinstance(func, ast.Name):
                name = func.id
            elif isinstance(func, ast.Attribute):
                name = func.attr
            if name not in fk_call_names:
                continue

            # First positional arg is the "table.column" reference literal.
            if not node.args:
                continue
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                ref = first.value
                table = ref.split(".", 1)[0]
                if not table.startswith("notes"):
                    violations.append(f"{name}({ref!r}) references non-knowsys table")
            elif isinstance(first, ast.List) and all(
                isinstance(el, ast.Constant) and isinstance(el.value, str) for el in first.elts
            ):
                # ForeignKeyConstraint([...], [...]) form: second arg holds refs.
                if len(node.args) >= 2 and isinstance(node.args[1], ast.List):
                    for el in node.args[1].elts:
                        if isinstance(el, ast.Constant) and isinstance(el.value, str):
                            ref = el.value
                            table = ref.split(".", 1)[0]
                            if not table.startswith("notes"):
                                violations.append(f"{name} references non-knowsys table {ref!r}")

        assert not violations, (
            "Cross-plugin FK detected in knowsys_a001_initial (ADR-007 violation):\n  "
            + "\n  ".join(violations)
        )

    def test_pgvector_column_dimension_768(self) -> None:
        """Migration declares ``vector(768)`` for the embedding column (ADR-036).

        bge-base-en-v1.5 outputs 768-dimensional embeddings. A mismatch
        here would silently accept the wrong model at ingest time.
        """
        source = _MIGRATION_PATH.read_text()
        assert "vector(768)" in source, (
            "Expected literal 'vector(768)' in knowsys_a001_initial.py "
            "(ADR-036 pins bge-base-en-v1.5 at 768 dims)."
        )
        # Guard against silent dimension drift.
        for bad_dim in ("vector(384)", "vector(512)", "vector(1024)", "vector(1536)"):
            assert bad_dim not in source, (
                f"Unexpected dimension {bad_dim!r} in migration — ADR-036 "
                "requires exactly 768 for bge-base-en-v1.5."
            )


# =========================================================================
# Supplementary: revision identity + downgrade tearing down indexes cleanly.
# =========================================================================


class TestKnowsysMigrationMetadata:
    """Quick sanity checks on the Alembic revision metadata."""

    def test_revision_id_matches_adr_022(self) -> None:
        mod = _load_migration_module()
        assert mod.revision == "knowsys_a001_initial", (
            f"revision id {mod.revision!r} does not match ADR-022 naming"
        )

    def test_down_revision_is_none(self) -> None:
        """Green-field migration — first revision in the Knowsys branch."""
        mod = _load_migration_module()
        assert mod.down_revision is None

    def test_branch_labels_include_knowsys(self) -> None:
        mod = _load_migration_module()
        labels = mod.branch_labels
        # Accept either a bare string or a tuple/list containing "knowsys".
        assert labels == "knowsys" or (isinstance(labels, (tuple, list)) and "knowsys" in labels)


@pytest.mark.parametrize("table_name", sorted(KNOWSYS_TABLES))
def test_upgrade_populates_named_table(table_name: str) -> None:
    """Parametrized companion to :meth:`test_upgrade_creates_all_tables`.

    Isolates the failure per-table so a regression tells you which table
    broke without eyeballing the set-diff message.
    """
    mod = _load_migration_module()
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mod.upgrade()
            present = set(sa.inspect(conn).get_table_names())
    assert table_name in present, f"upgrade did not create {table_name}"


# =========================================================================
# Hygiene guard — added after the Slice 2.3 stray-scaffold-migration
# incident (2026-06-30). Fail loudly on any migration file that doesn't
# belong to the Knowsys branch, so we catch the problem locally instead
# of on a live-DB dry-run.
# =========================================================================


def test_only_knowsys_migrations_present() -> None:
    """Every ``.py`` file under ``versions/`` must be a Knowsys migration.

    Rules:
    * Filename starts with ``knowsys_``.
    * The module declares ``branch_labels`` containing ``"knowsys"``.

    Rationale: on 2026-06-30 a stray ``scaffold_a00001_initial.py`` file
    was left in ``versions/`` after Slice 2.1 bootstrapping. Alembic saw
    it as a second, independent migration graph and refused to run with
    the "Multiple head revisions" error. This test prevents recurrence.
    """
    versions_dir = _MIGRATION_PATH.parent
    stray: list[str] = []
    wrong_branch: list[str] = []
    for py_file in sorted(versions_dir.glob("*.py")):
        # Skip conventional Python package markers.
        if py_file.name == "__init__.py":
            continue
        if not py_file.name.startswith("knowsys_"):
            stray.append(py_file.name)
            continue
        # Parse without importing so we don't execute unrelated migration
        # bodies at collection time. Alembic templates use ``AnnAssign``
        # (``branch_labels: str | Sequence[str] | None = ("knowsys",)``);
        # older hand-written revisions may use plain ``Assign``. Handle both.
        tree = ast.parse(py_file.read_text())
        labels_value: object = None
        for node in ast.walk(tree):
            if isinstance(node, ast.AnnAssign):
                target = node.target
                if (
                    isinstance(target, ast.Name)
                    and target.id == "branch_labels"
                    and node.value is not None
                ):
                    labels_value = ast.literal_eval(node.value)
                    break
            elif isinstance(node, ast.Assign):
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name) and tgt.id == "branch_labels":
                        labels_value = ast.literal_eval(node.value)
                        break
        if not (
            labels_value == "knowsys"
            or (isinstance(labels_value, (tuple, list)) and "knowsys" in labels_value)
        ):
            wrong_branch.append(py_file.name)

    assert not stray, (
        f"Non-Knowsys migration file(s) found under versions/: {stray}. "
        "Only ``knowsys_*.py`` belongs here. Delete stray files (they're "
        "almost certainly copy-paste artifacts from another plugin's "
        "scaffolding)."
    )
    assert not wrong_branch, (
        f"Migration file(s) missing ``branch_labels=('knowsys',)``: {wrong_branch}. "
        "Every Knowsys migration must declare the ``knowsys`` branch label."
    )
