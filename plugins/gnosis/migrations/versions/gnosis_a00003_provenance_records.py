"""gnosis_a00003_provenance_records — Slice 4.J provenance persistence.

Introduces the ``provenance_records`` table (spec §4.J / §5 migration #4)
that persists every emitted :class:`~rigpa.protocols.provenance.ProvenanceRecord`
for audit purposes. Every SYNTHESIZE-stage claim will emit one row, keyed
by ``(thread_id, claim_id)``.

Column layout (aligned with Slice 4.J spec §4.J.data-contract):

    id                    UUID PK (server-generated via pgcrypto)
    thread_id             TEXT NOT NULL — logical FK to research_threads.thread_id
    claim_id              TEXT NOT NULL — logical FK to synthesised claims
    source_url            TEXT NOT NULL
    retrieval_timestamp   TIMESTAMPTZ NOT NULL
    embedding_model_id    TEXT NOT NULL
    confidence            DOUBLE PRECISION NOT NULL
    trust_tier            SMALLINT NOT NULL
    license               TEXT NULL
    commit_sha            TEXT NULL
    content_hash          TEXT NOT NULL
    created_at            TIMESTAMPTZ DEFAULT now()

Index on ``(thread_id, claim_id)`` — SYNTHESIZE writes and DELIVER + Forge
lookups both fan out by that pair.

ADR-007 (no cross-plugin FKs): both ``thread_id`` and ``claim_id`` are
logical FKs — no DB-level FK is declared. ``thread_id`` matches the
``String(64)`` UUID-hex convention set by ``gnosis_a00002``.

ADR-022 revision naming: ``gnosis_a00003_provenance_records``.
Down-revision is ``gnosis_a00002_research_tables``.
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


# --- Alembic identifiers -------------------------------------------------
revision: str = "gnosis_a00003_provenance_records"
down_revision: str | None = "gnosis_a00002_research_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

log = logging.getLogger("alembic.gnosis_a00003_provenance_records")


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _try_execute(sql: str, label: str) -> None:
    """Execute DDL; warn instead of raising on dialects that lack support.

    Mirrors the Slice 4.3 migration pattern so the SQLite fast-path in CI
    (which omits Postgres-specific features like partial indexes) still
    upgrades cleanly.
    """
    bind = op.get_bind()
    try:
        bind.execute(sa.text(sql))
    except DatabaseError as exc:  # pragma: no cover — environment dependent
        log.warning("gnosis_a00003: %s skipped: %s", label, exc)


def upgrade() -> None:
    """Create ``provenance_records`` and its ``(thread_id, claim_id)`` index."""
    if _is_postgres():
        # pgcrypto is a no-op on PG >= 13 (gen_random_uuid ships in
        # pg_catalog) but installing defensively is cheap and mirrors
        # gnosis_a00002.
        _try_execute(
            "CREATE EXTENSION IF NOT EXISTS pgcrypto;",
            "CREATE EXTENSION pgcrypto",
        )

    op.create_table(
        "provenance_records",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        # thread_id: text (UUID hex) — matches research_threads.thread_id.
        sa.Column("thread_id", sa.String(length=64), nullable=False),
        # claim_id: text — free-form UUID hex assigned by SYNTHESIZE.
        sa.Column("claim_id", sa.String(length=64), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column(
            "retrieval_timestamp",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column("embedding_model_id", sa.String(length=128), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("trust_tier", sa.SmallInteger(), nullable=False),
        sa.Column("license", sa.String(length=64), nullable=True),
        sa.Column("commit_sha", sa.String(length=64), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_provenance_records_thread_claim",
        "provenance_records",
        ["thread_id", "claim_id"],
    )


def downgrade() -> None:
    """Drop ``provenance_records`` and its index."""
    op.drop_index(
        "ix_provenance_records_thread_claim",
        table_name="provenance_records",
    )
    op.drop_table("provenance_records")
