"""Knowsys ORM model tests \u2014 Phase 2 Slice 2.2 verification (\u00a77 taxonomy).

Contract goals:

- ``register_models()`` populates ``Base.metadata`` with every Knowsys table.
- No model exposes a multi-tenant / namespace / owner column (ADR-002).
- No SQLAlchemy ``ForeignKey`` targets a table outside the Knowsys prefix
  (ADR-007). Within-plugin FKs are permitted.
- ``ReviewCard`` carries the FSRS field set required by ADR-018.
"""

from __future__ import annotations

import re
from typing import Final

import pytest
from rigpa.db.base import Base
from rigpa_knowsys.db import register_models
from rigpa_knowsys.models import (
    ExportEnvelope,
    Note,
    NoteAttachment,
    NoteEmbedding,
    NoteIngestJob,
    NoteLink,
    NoteTag,
    NoteTagAssoc,
    ReviewCard,
    SavedQuery,
)

# Every table the plugin owns. Keep this list in sync with
# ``rigpa_knowsys.models.__init__``.
EXPECTED_TABLES: Final[frozenset[str]] = frozenset(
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

# Column-name substrings that would indicate a multi-tenant / namespace /
# multi-user residue slipping through from the Gnosis-KB port. ADR-002 says
# Knowsys is single-user; the FSRS scheduler ``state`` column is explicitly
# allow-listed.
FORBIDDEN_COLUMN_SUBSTRINGS: Final[tuple[str, ...]] = (
    "tenant",
    "namespace",
    "owner_id",
    "user_id",
    "org_id",
    "organization_id",
    "workspace_id",
    "account_id",
)

# Regex tokens that look like a legitimate FK target string, e.g. "notes.id"
# or "notes_tags.id". A ForeignKey referencing a table whose leading token is
# outside this allow-list would signal a cross-plugin dependency (ADR-007).
_FK_TABLE_RE: Final[re.Pattern[str]] = re.compile(r"^([a-z_][a-z0-9_]*)\.")


# ---------------------------------------------------------------------------
# Metadata population
# ---------------------------------------------------------------------------


def test_register_models_populates_metadata() -> None:
    """``register_models()`` attaches all Knowsys tables to the shared metadata."""
    register_models()
    present = set(Base.metadata.tables)
    missing = EXPECTED_TABLES - present
    assert not missing, f"register_models() left tables out of Base.metadata: {sorted(missing)}"


def test_register_models_is_idempotent() -> None:
    """Repeat calls are no-ops \u2014 the Python import cache guarantees this."""
    register_models()
    first = set(Base.metadata.tables)
    register_models()
    second = set(Base.metadata.tables)
    assert first == second


def test_every_model_class_is_registered() -> None:
    """Each declared class produces a mapped table with the expected name."""
    register_models()
    class_to_table = {
        ExportEnvelope: "notes_export_envelopes",
        Note: "notes",
        NoteAttachment: "notes_attachments",
        NoteEmbedding: "notes_embeddings",
        NoteIngestJob: "notes_ingest_jobs",
        NoteLink: "notes_links",
        NoteTag: "notes_tags",
        NoteTagAssoc: "notes_tag_associations",
        ReviewCard: "notes_review_cards",
        SavedQuery: "notes_saved_queries",
    }
    for cls, expected_tablename in class_to_table.items():
        assert cls.__tablename__ == expected_tablename, (
            f"{cls.__name__} maps to {cls.__tablename__!r}, expected {expected_tablename!r}"
        )


# ---------------------------------------------------------------------------
# ADR-002 \u2014 single-user, no multi-tenant residue
# ---------------------------------------------------------------------------


def test_no_namespace_field_on_any_model() -> None:
    """No table under Knowsys exposes an owner / tenant / namespace column."""
    register_models()
    violations: list[str] = []
    for table_name in EXPECTED_TABLES:
        table = Base.metadata.tables[table_name]
        for col in table.columns:
            lowered = col.name.lower()
            for forbidden in FORBIDDEN_COLUMN_SUBSTRINGS:
                if forbidden in lowered:
                    violations.append(f"{table_name}.{col.name} (matches {forbidden!r})")
    assert not violations, (
        "ADR-002 violation \u2014 multi-tenant / namespace columns found:\n  "
        + "\n  ".join(violations)
    )


# ---------------------------------------------------------------------------
# ADR-007 \u2014 no cross-plugin FKs
# ---------------------------------------------------------------------------


def test_no_cross_plugin_fk() -> None:
    """Every ForeignKey target must reference a Knowsys-owned table."""
    register_models()
    violations: list[str] = []
    for table_name in EXPECTED_TABLES:
        table = Base.metadata.tables[table_name]
        for col in table.columns:
            for fk in col.foreign_keys:
                target = str(fk.column.table.name)
                # Allow-list: target must be one of the Knowsys tables.
                if target not in EXPECTED_TABLES:
                    violations.append(
                        f"{table_name}.{col.name} -> {target}."
                        f"{fk.column.name} (target is not a Knowsys table)"
                    )
                # Also parse the raw target spec for defensive reasons \u2014
                # protects against unresolved string FKs sneaking in.
                spec = str(fk.target_fullname)
                m = _FK_TABLE_RE.match(spec)
                if m and m.group(1) not in EXPECTED_TABLES:
                    violations.append(
                        f"{table_name}.{col.name} -> {spec} (unresolved cross-plugin target)"
                    )
    assert not violations, (
        "ADR-007 violation \u2014 cross-plugin foreign keys found:\n  " + "\n  ".join(violations)
    )


# ---------------------------------------------------------------------------
# ADR-018 \u2014 FSRS scheduler fields
# ---------------------------------------------------------------------------


FSRS_REQUIRED_COLUMNS: Final[dict[str, type]] = {
    # column_name : Python type expected in the ORM ``Mapped[...]`` annotation
    "stability": float,
    "difficulty": float,
    "scheduled_days": int,
    "reps": int,
    "lapses": int,
    "state": str,
}


def test_review_card_fsrs_fields_present() -> None:
    """``notes_review_cards`` carries the six FSRS state columns (ADR-018)."""
    register_models()
    table = Base.metadata.tables["notes_review_cards"]
    column_names = {col.name for col in table.columns}
    missing = set(FSRS_REQUIRED_COLUMNS) - column_names
    assert not missing, f"ReviewCard is missing FSRS columns required by ADR-018: {sorted(missing)}"


def test_review_card_state_default_is_new() -> None:
    """The ``state`` column defaults to ``'NEW'`` at the database layer."""
    register_models()
    state_col = Base.metadata.tables["notes_review_cards"].columns["state"]
    default = state_col.server_default
    assert default is not None, "state column must have a server_default"
    # Compiled default is a ``DefaultClause`` wrapping the text expression.
    assert "NEW" in str(default.arg), f"unexpected server_default for state: {default.arg!r}"


# ---------------------------------------------------------------------------
# Structural spot-checks (defence-in-depth against silent drift)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("table_name", "column_name"),
    [
        ("notes", "id"),
        ("notes", "title"),
        ("notes", "body"),
        ("notes", "body_tsv"),
        ("notes", "para_folder"),
        ("notes", "content_hash"),
        ("notes", "deleted_at"),
        ("notes_embeddings", "embedding"),
        ("notes_embeddings", "model_name"),
        ("notes_links", "raw_target"),
        ("notes_links", "is_broken"),
        ("notes_ingest_jobs", "state"),
        ("notes_attachments", "storage_path"),
        ("notes_attachments", "size_bytes"),
        ("notes_saved_queries", "query_dsl"),
        ("notes_export_envelopes", "envelope_json_hash"),
    ],
)
def test_expected_columns_exist(table_name: str, column_name: str) -> None:
    """Fail loudly if a spec column silently disappears from the ORM."""
    register_models()
    table = Base.metadata.tables[table_name]
    assert column_name in table.columns, (
        f"{table_name}.{column_name} is required by Phase 2 \u00a75 but missing"
    )
