"""kernel_bootstrap — Phase 1 kernel substrate (Group C — Slice 1.C1).

Creates the six kernel tables defined in ADRs 008/012/014/015/022 and enables
the two Postgres extensions the kernel relies on (TimescaleDB + pgvector).

Tables created (all in the ``public`` schema)::

    intentions          (APEX  — ADR-014)
    resources           (APEX  — ADR-014)
    events_outbox       (S2 EventBus — ADR-008)
    event_subscriptions (S2 EventBus — ADR-008)
    axioms              (GUTOE — ADR-015)
    secrets_meta        (Secrets metadata only — ADR-012)

Spec deviation
--------------
The Phase 1 spec frames this migration as if it were the *initial* migration
(rev id ``0001_kernel_bootstrap``, down_revision ``None``). In this repo the
initial schema migration ``b0a322677f34_initial_schema`` already exists and
holds the historical kernel/domain tables. To avoid rewriting history mid-phase
we **chain** this migration after ``b0a322677f34``:

* ``revision = "0001_kernel_bootstrap"``
* ``down_revision = "b0a322677f34"``

The Slice 1.C1 acceptance contract — *upgrade head → downgrade base → upgrade
head exits 0 twice* — still holds: ``downgrade base`` walks back through both
revisions, and ``upgrade head`` walks forward through both. The kernel tables
are bootstrapped iff the migration history is at or beyond
``0001_kernel_bootstrap``.

Extension creation is wrapped in a non-fatal warning path: a Postgres image
without ``timescaledb`` pre-installed (CI fast-path, SQLite dev DBs) will log
the failure and continue. ``vector`` is also guarded.
"""

from __future__ import annotations

import logging
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.exc import DatabaseError

from alembic import op

# revision identifiers, used by Alembic
revision: str = "0001_kernel_bootstrap"
down_revision: Union[str, None] = "b0a322677f34"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.kernel_bootstrap")


def _try_execute(sql: str, label: str) -> None:
    """Execute DDL; log a warning instead of raising on dialects/images that
    do not support the statement (e.g. SQLite test DBs, vanilla Postgres
    without TimescaleDB or pgvector pre-installed).
    """
    bind = op.get_bind()
    try:
        bind.execute(sa.text(sql))
    except DatabaseError as exc:  # pragma: no cover — environment dependent
        log.warning("kernel_bootstrap: %s skipped: %s", label, exc)


def upgrade() -> None:
    # ── Postgres extensions ──────────────────────────────────────────────────
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        _try_execute(
            "CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;",
            "CREATE EXTENSION timescaledb",
        )
        _try_execute(
            "CREATE EXTENSION IF NOT EXISTS vector;",
            "CREATE EXTENSION vector",
        )

    # ── intentions (APEX — ADR-014) ──────────────────────────────────────────
    op.create_table(
        "intentions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("subject", sa.String(64), nullable=False),
        sa.Column("target_trajectory", sa.JSON(), nullable=False),
        sa.Column("current_state", sa.JSON(), nullable=False),
        sa.Column("time_horizon", sa.DateTime(timezone=True), nullable=True),
        sa.Column("owning_domain", sa.String(64), nullable=False),
        sa.Column(
            "change_approval_tier",
            sa.String(32),
            nullable=False,
            server_default="HUMAN_REVIEW",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # ── resources (APEX — ADR-014) ───────────────────────────────────────────
    op.create_table(
        "resources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column("current_balance", sa.Numeric(20, 4), nullable=False),
        sa.Column("unit", sa.String(32), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # ── events_outbox (ADR-008) ──────────────────────────────────────────────
    op.create_table(
        "events_outbox",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("stream", sa.String(128), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "schema_version",
            sa.String(16),
            nullable=False,
            server_default="v1",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_events_outbox_stream",
        "events_outbox",
        ["stream"],
    )
    op.create_index(
        "ix_events_outbox_created_at",
        "events_outbox",
        ["created_at"],
    )

    # ── event_subscriptions (ADR-008) ────────────────────────────────────────
    op.create_table(
        "event_subscriptions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("subscriber", sa.String(128), nullable=False),
        sa.Column("stream", sa.String(128), nullable=False),
        sa.Column("last_seen_id", sa.String(64), nullable=True),
        sa.UniqueConstraint(
            "subscriber",
            "stream",
            name="uq_event_subscriptions_pair",
        ),
    )

    # ── axioms (GUTOE — ADR-015) ─────────────────────────────────────────────
    op.create_table(
        "axioms",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("urn", sa.String(256), nullable=False, unique=True),
        sa.Column("namespace", sa.String(128), nullable=False),
        sa.Column("slug", sa.String(128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    # ── secrets_meta (ADR-012 — metadata only, no raw secrets) ───────────────
    op.create_table(
        "secrets_meta",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("key_name", sa.String(128), nullable=False, unique=True),
        sa.Column("last_rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checksum", sa.String(64), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("secrets_meta")
    op.drop_table("axioms")
    op.drop_table("event_subscriptions")
    op.drop_index("ix_events_outbox_created_at", table_name="events_outbox")
    op.drop_index("ix_events_outbox_stream", table_name="events_outbox")
    op.drop_table("events_outbox")
    op.drop_table("resources")
    op.drop_table("intentions")

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        _try_execute("DROP EXTENSION IF EXISTS vector;", "DROP EXTENSION vector")
        _try_execute(
            "DROP EXTENSION IF EXISTS timescaledb CASCADE;",
            "DROP EXTENSION timescaledb",
        )
