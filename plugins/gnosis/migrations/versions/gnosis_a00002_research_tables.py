"""gnosis_a00002_research_tables — Slice 4.3 Gnosis research pipeline tables.

Introduces the two Gnosis-owned tables that persist a research thread and
the per-stage records emitted by SCOPE / SEARCH / SYNTHESIZE / VALIDATE
/ CRITIQUE / DELIVER::

    research_threads   -- one row per user research invocation
    research_stages    -- one row per (thread, stage) pair

Both tables live in the default (public) Postgres schema. Slice 4.3 does
**not** introduce a per-plugin ``rigpa_gnosis`` schema — the reconciliation
map's D6 pragmatic ordering + ADR-007's within-plugin-FK carveout make a
default-schema layout easier to reason about while the wider platform
schema-namespacing story is still fluid. If ADR-007 is later strengthened
to mandate per-plugin schemas, a follow-on migration can move both tables.

ADR-007 (no cross-plugin FKs) — the only FK declared here is
``research_stages.thread_id`` → ``research_threads.thread_id``. Both
tables are Gnosis-owned so this is a within-plugin FK and permitted.

ADR-022 revision naming: ``gnosis_a00002_research_tables``.
Down-revision is ``gnosis_a00001_initial``.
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
revision: str = "gnosis_a00002_research_tables"
down_revision: str | None = "gnosis_a00001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

log = logging.getLogger("alembic.gnosis_a00002_research_tables")


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def _try_execute(sql: str, label: str) -> None:
    """Execute DDL; warn instead of raising on dialects that lack support.

    Mirrors the Knowsys migration pattern so a SQLite fast-path in CI
    that omits Postgres-specific features (partial indexes, pgcrypto)
    still upgrades cleanly.
    """
    bind = op.get_bind()
    try:
        bind.execute(sa.text(sql))
    except DatabaseError as exc:  # pragma: no cover — environment dependent
        log.warning("gnosis_a00002: %s skipped: %s", label, exc)


def upgrade() -> None:
    """Create the two Gnosis research-pipeline tables."""
    if _is_postgres():
        # gen_random_uuid() ships in pg_catalog on PG >= 13 but the extension
        # is a no-op there; installing it defensively for older servers.
        _try_execute(
            "CREATE EXTENSION IF NOT EXISTS pgcrypto;",
            "CREATE EXTENSION pgcrypto",
        )

    # --- research_threads ------------------------------------------------
    #
    # thread_id: string primary key (uuid hex) so LangGraph's ``thread_id``
    # (used as its checkpoint key) is the same value stored here. Keeping
    # it as text rather than UUID sidesteps a driver-level ``bytes``/``str``
    # round-trip in the ``ON CONFLICT`` path used by the SCOPE node's
    # persistence helper.
    op.create_table(
        "research_threads",
        sa.Column("thread_id", sa.String(length=64), primary_key=True),
        sa.Column("raw_query", sa.Text(), nullable=False),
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
    if _is_postgres():
        _try_execute(
            "CREATE INDEX ix_research_threads_created_at_desc "
            "ON research_threads (created_at DESC);",
            "ix_research_threads_created_at_desc",
        )

    # --- research_stages -------------------------------------------------
    #
    # (thread_id, stage) is unique per row — each stage of a given thread
    # runs at most once (retries overwrite via ON CONFLICT DO UPDATE in
    # the node code). ``scope_hash`` is nullable because non-SCOPE stages
    # inherit the SCOPE hash but might not carry a fresh one; Slice 4.4+
    # will normalise this.
    op.create_table(
        "research_stages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "thread_id",
            sa.String(length=64),
            sa.ForeignKey("research_threads.thread_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stage", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("scope_hash", sa.CHAR(length=64), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("thread_id", "stage", name="uq_research_stages_thread_stage"),
    )
    op.create_index("ix_research_stages_thread_id", "research_stages", ["thread_id"])
    op.create_index("ix_research_stages_stage", "research_stages", ["stage"])
    op.create_index("ix_research_stages_status", "research_stages", ["status"])


def downgrade() -> None:
    """Drop the two Gnosis research-pipeline tables in reverse order.

    ``research_stages`` first (holds the FK), then ``research_threads``.
    The pgcrypto extension is intentionally left in place — Knowsys and
    other plugins depend on it.
    """
    op.drop_index("ix_research_stages_status", table_name="research_stages")
    op.drop_index("ix_research_stages_stage", table_name="research_stages")
    op.drop_index("ix_research_stages_thread_id", table_name="research_stages")
    op.drop_table("research_stages")

    if _is_postgres():
        _try_execute(
            "DROP INDEX IF EXISTS ix_research_threads_created_at_desc;",
            "drop ix_research_threads_created_at_desc",
        )
    op.drop_table("research_threads")
