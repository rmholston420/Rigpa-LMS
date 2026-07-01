"""knowsys_a001_initial — squash Gnosis-KB migrations into a single initial revision.

Creates the full Knowsys schema from scratch per Phase 2 spec §5 and the
ORM models landed in Slice 2.2. Replaces Gnosis-KB's 8 chained migrations
with one green-field revision (ADR-022 naming: ``knowsys_<hex>_<slug>``).

Tables created (10)::

    notes                     -- primary note record
    notes_embeddings          -- pgvector(768) rows, HNSW cosine
    notes_links               -- wikilink edges (broken-link tolerant)
    notes_attachments         -- binary attachments, content-hash dedup
    notes_ingest_jobs         -- ingest state machine
    notes_tags                -- unique tag names
    notes_tag_associations    -- notes <-> notes_tags (composite PK)
    notes_review_cards        -- FSRS scheduler state (ADR-018)
    notes_saved_queries       -- Dataview-style saved queries
    notes_export_envelopes    -- signed vault-export receipts

Extensions:

- ``vector`` (pgvector) — required for ``notes_embeddings.embedding``.
  Guarded with ``CREATE EXTENSION IF NOT EXISTS`` and wrapped in a
  non-fatal warning path so CI SQLite fast-paths can skip. HNSW /
  GIN index creation is dialect-guarded for the same reason.

ADR-007 (no cross-plugin FKs) — this migration declares FKs **only**
within the Knowsys plugin (``notes_tag_associations.note_id`` →
``notes.id``, ``notes_tag_associations.tag_id`` → ``notes_tags.id``).
No FK references any table outside the ``notes*`` namespace. The
Slice 2.3 test ``test_no_cross_plugin_fk_in_migration`` enforces this
by AST-scanning this file.

§5 gap: ``notes_saved_queries`` has no §5 schema entry; the schema
below mirrors ``models/query.py`` and matches the docstring flag left
in Slice 2.2 for a future spec update.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DatabaseError

if TYPE_CHECKING:
    from collections.abc import Sequence

# --- Alembic identifiers (ADR-022) ---------------------------------------
revision: str = "knowsys_a001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = ("knowsys",)
depends_on: str | Sequence[str] | None = None

log = logging.getLogger("alembic.knowsys_a001_initial")


def _try_execute(sql: str, label: str) -> None:
    """Execute DDL; warn instead of raising on dialects that lack support.

    Mirrors the kernel bootstrap pattern: CI SQLite fast-paths and vanilla
    Postgres images without pgvector should log and continue rather than
    fail the whole migration run.
    """
    bind = op.get_bind()
    try:
        bind.execute(sa.text(sql))
    except DatabaseError as exc:  # pragma: no cover — environment dependent
        log.warning("knowsys_a001: %s skipped: %s", label, exc)


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


# =========================================================================
# upgrade
# =========================================================================


def upgrade() -> None:
    """Create the Knowsys schema from an empty database."""
    # --- Postgres extensions ---------------------------------------------
    # ``pgcrypto`` provides ``gen_random_uuid()`` on Postgres < 13. On PG >= 13
    # the function ships in ``pg_catalog`` so the CREATE EXTENSION is a no-op,
    # but we install it defensively so this migration works across supported
    # versions without operator intervention.
    if _is_postgres():
        _try_execute(
            "CREATE EXTENSION IF NOT EXISTS pgcrypto;",
            "CREATE EXTENSION pgcrypto",
        )
        _try_execute(
            "CREATE EXTENSION IF NOT EXISTS vector;",
            "CREATE EXTENSION vector",
        )

    # --- notes -----------------------------------------------------------
    # ``body_tsv`` is added dialect-conditionally after ``create_table``:
    # only Postgres supports ``TSVECTOR`` + ``GENERATED ALWAYS AS``.
    op.create_table(
        "notes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column(
            "type",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'note'"),
        ),
        sa.Column(
            "para_folder",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'00-inbox'"),
        ),
        sa.Column("content_hash", sa.CHAR(length=64), nullable=True, unique=True),
        sa.Column("external_ref", sa.Text(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("gutoe_concept_urn", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    if _is_postgres():
        _try_execute(
            "ALTER TABLE notes ADD COLUMN body_tsv tsvector "
            "GENERATED ALWAYS AS (to_tsvector('english', body)) STORED;",
            "add generated body_tsv column",
        )
        _try_execute(
            "CREATE INDEX ix_notes_body_tsv_gin ON notes USING gin (body_tsv);",
            "ix_notes_body_tsv_gin",
        )
    op.create_index("ix_notes_para_folder", "notes", ["para_folder"])
    op.create_index("ix_notes_type", "notes", ["type"])
    if _is_postgres():
        _try_execute(
            "CREATE INDEX ix_notes_created_at_desc ON notes (created_at DESC);",
            "ix_notes_created_at_desc",
        )
        _try_execute(
            "CREATE INDEX ix_notes_external_ref ON notes (external_ref) "
            "WHERE external_ref IS NOT NULL;",
            "ix_notes_external_ref",
        )

    # --- notes_embeddings (pgvector) -------------------------------------
    # Create the base table without the `embedding` column, then add it
    # via raw dialect-specific SQL so we don't need the pgvector Python
    # package at Alembic import time. SQLite fast-paths get a JSON column
    # instead of vector(768) (index/HNSW are skipped there anyway).
    op.create_table(
        "notes_embeddings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("note_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "model_name",
            sa.String(length=128),
            nullable=False,
            server_default=sa.text("'BAAI/bge-base-en-v1.5'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    if _is_postgres():
        _try_execute(
            "ALTER TABLE notes_embeddings ADD COLUMN embedding vector(768) NOT NULL;",
            "add vector(768) embedding column",
        )
        _try_execute(
            "CREATE INDEX ix_notes_embeddings_hnsw ON notes_embeddings "
            "USING hnsw (embedding vector_cosine_ops) "
            "WITH (m = 16, ef_construction = 64);",
            "ix_notes_embeddings_hnsw",
        )
    else:
        # SQLite fallback keeps the schema round-trippable in dialect-agnostic tests.
        op.add_column(
            "notes_embeddings",
            sa.Column("embedding", sa.JSON(), nullable=True),
        )
    op.create_index("ix_notes_embeddings_note_id", "notes_embeddings", ["note_id"])

    # --- notes_links -----------------------------------------------------
    op.create_table(
        "notes_links",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("source_note_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_note_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("anchor_text", sa.Text(), nullable=False),
        sa.Column("raw_target", sa.Text(), nullable=False),
        sa.Column(
            "is_broken",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_notes_links_source_note_id", "notes_links", ["source_note_id"])
    if _is_postgres():
        _try_execute(
            "CREATE INDEX ix_notes_links_target_note_id ON notes_links (target_note_id) "
            "WHERE target_note_id IS NOT NULL;",
            "ix_notes_links_target_note_id",
        )
    op.create_index("ix_notes_links_is_broken", "notes_links", ["is_broken"])

    # --- notes_attachments -----------------------------------------------
    op.create_table(
        "notes_attachments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("note_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_hash", sa.CHAR(length=64), nullable=False, unique=True),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_notes_attachments_note_id", "notes_attachments", ["note_id"])
    op.create_index("ix_notes_attachments_content_hash", "notes_attachments", ["content_hash"])

    # --- notes_ingest_jobs -----------------------------------------------
    op.create_table(
        "notes_ingest_jobs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("note_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("original_filename", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("content_hash", sa.CHAR(length=64), nullable=False),
        sa.Column(
            "state",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'QUEUED'"),
        ),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_notes_ingest_jobs_state", "notes_ingest_jobs", ["state"])
    op.create_index("ix_notes_ingest_jobs_content_hash", "notes_ingest_jobs", ["content_hash"])
    if _is_postgres():
        _try_execute(
            "CREATE INDEX ix_notes_ingest_jobs_created_at_desc "
            "ON notes_ingest_jobs (created_at DESC);",
            "ix_notes_ingest_jobs_created_at_desc",
        )

    # --- notes_tags ------------------------------------------------------
    op.create_table(
        "notes_tags",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    # --- notes_tag_associations (within-plugin FKs allowed by ADR-007) ---
    op.create_table(
        "notes_tag_associations",
        sa.Column(
            "note_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("notes.id"),
            primary_key=True,
        ),
        sa.Column(
            "tag_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("notes_tags.id"),
            primary_key=True,
        ),
    )
    op.create_index("ix_notes_tag_associations_tag_id", "notes_tag_associations", ["tag_id"])

    # --- notes_review_cards (FSRS — ADR-018) -----------------------------
    op.create_table(
        "notes_review_cards",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("note_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("front", sa.Text(), nullable=False),
        sa.Column("back", sa.Text(), nullable=False),
        sa.Column("stability", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("difficulty", sa.Float(), nullable=False, server_default=sa.text("0.0")),
        sa.Column("scheduled_days", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("reps", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("lapses", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "state",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'NEW'"),
        ),
        sa.Column(
            "due_date",
            sa.Date(),
            nullable=False,
            server_default=sa.text("current_date"),
        ),
        sa.Column("last_review", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_notes_review_cards_note_id", "notes_review_cards", ["note_id"])
    op.create_index("ix_notes_review_cards_due_date", "notes_review_cards", ["due_date"])
    op.create_index("ix_notes_review_cards_state", "notes_review_cards", ["state"])

    # --- notes_saved_queries (§5 gap; see module docstring) --------------
    op.create_table(
        "notes_saved_queries",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
        sa.Column("query_dsl", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_notes_saved_queries_name", "notes_saved_queries", ["name"])

    # --- notes_export_envelopes ------------------------------------------
    op.create_table(
        "notes_export_envelopes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("exported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("note_count", sa.Integer(), nullable=False),
        sa.Column("signature", sa.Text(), nullable=False),
        sa.Column("envelope_json_hash", sa.CHAR(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )


# =========================================================================
# downgrade
# =========================================================================


def downgrade() -> None:
    """Drop the Knowsys schema in reverse-dependency order.

    Only ``notes_tag_associations`` holds FKs (to ``notes`` and ``notes_tags``),
    so it must be dropped before either parent. All other tables have no
    DB-level FK dependencies (ADR-007) and can be dropped independently.

    The pgvector extension is intentionally left in place — it may be used
    by other plugins in later phases. Only Knowsys-owned tables and indexes
    are torn down here.
    """
    # Drop leaves first
    op.drop_table("notes_export_envelopes")
    op.drop_index("ix_notes_saved_queries_name", table_name="notes_saved_queries")
    op.drop_table("notes_saved_queries")

    op.drop_index("ix_notes_review_cards_state", table_name="notes_review_cards")
    op.drop_index("ix_notes_review_cards_due_date", table_name="notes_review_cards")
    op.drop_index("ix_notes_review_cards_note_id", table_name="notes_review_cards")
    op.drop_table("notes_review_cards")

    op.drop_index("ix_notes_tag_associations_tag_id", table_name="notes_tag_associations")
    op.drop_table("notes_tag_associations")
    op.drop_table("notes_tags")

    if _is_postgres():
        _try_execute(
            "DROP INDEX IF EXISTS ix_notes_ingest_jobs_created_at_desc;",
            "drop ix_notes_ingest_jobs_created_at_desc",
        )
    op.drop_index("ix_notes_ingest_jobs_content_hash", table_name="notes_ingest_jobs")
    op.drop_index("ix_notes_ingest_jobs_state", table_name="notes_ingest_jobs")
    op.drop_table("notes_ingest_jobs")

    op.drop_index("ix_notes_attachments_content_hash", table_name="notes_attachments")
    op.drop_index("ix_notes_attachments_note_id", table_name="notes_attachments")
    op.drop_table("notes_attachments")

    op.drop_index("ix_notes_links_is_broken", table_name="notes_links")
    if _is_postgres():
        _try_execute(
            "DROP INDEX IF EXISTS ix_notes_links_target_note_id;",
            "drop ix_notes_links_target_note_id",
        )
    op.drop_index("ix_notes_links_source_note_id", table_name="notes_links")
    op.drop_table("notes_links")

    op.drop_index("ix_notes_embeddings_note_id", table_name="notes_embeddings")
    if _is_postgres():
        _try_execute(
            "DROP INDEX IF EXISTS ix_notes_embeddings_hnsw;",
            "drop ix_notes_embeddings_hnsw",
        )
    op.drop_table("notes_embeddings")

    if _is_postgres():
        _try_execute(
            "DROP INDEX IF EXISTS ix_notes_external_ref;",
            "drop ix_notes_external_ref",
        )
        _try_execute(
            "DROP INDEX IF EXISTS ix_notes_created_at_desc;",
            "drop ix_notes_created_at_desc",
        )
    op.drop_index("ix_notes_type", table_name="notes")
    op.drop_index("ix_notes_para_folder", table_name="notes")
    if _is_postgres():
        _try_execute(
            "DROP INDEX IF EXISTS ix_notes_body_tsv_gin;",
            "drop ix_notes_body_tsv_gin",
        )
    op.drop_table("notes")
