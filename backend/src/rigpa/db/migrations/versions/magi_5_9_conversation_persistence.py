"""magi 5.9 conversation persistence

Creates the five ``magi_*`` conversation-persistence tables and their three
performance indexes (Slice 5.9). Plain Postgres only — no TimescaleDB /
hypertables (D2): ``TIMESTAMPTZ`` columns plus a composite
``(thread_id, created_at DESC)`` index carry the newest-first history query.

Chains onto the central head ``0001_kernel_bootstrap`` (D1 — one central
Alembic). Leaves the legacy ``deliberations`` table untouched (D3).

Revision ID: magi_5_9_persistence
Revises: 0001_kernel_bootstrap
Create Date: 2026-07-02

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic
revision: str = "magi_5_9_persistence"
down_revision: Union[str, None] = "0001_kernel_bootstrap"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "magi_threads",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("principal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "magi_messages",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("evidence_refs", postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"), nullable=True),
        sa.Column("tone_directive", postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["thread_id"], ["magi_threads.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_magi_messages_thread_created_desc",
        "magi_messages",
        ["thread_id", sa.text("created_at DESC")],
        unique=False,
    )

    op.create_table(
        "magi_councils",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("thread_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("message_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("strategy_requested", sa.Text(), nullable=False),
        sa.Column("strategy_used", sa.Text(), nullable=False),
        sa.Column("resolved_content", sa.Text(), nullable=False),
        sa.Column("dissent_summary", sa.Text(), nullable=True),
        sa.Column(
            "deadlock_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["thread_id"], ["magi_threads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["message_id"], ["magi_messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "magi_councillor_replies",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("council_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("councillor_id", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("sanitised_content", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("evidence_refs", postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite"), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_msg", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["council_id"], ["magi_councils.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_magi_councillor_replies_council_id",
        "magi_councillor_replies",
        ["council_id"],
        unique=False,
    )

    op.create_table(
        "magi_policy_cache",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("constitution_version", sa.Integer(), nullable=False),
        sa.Column("cedar_policy_text", sa.Text(), nullable=False),
        sa.Column(
            "loaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_magi_policy_cache_active",
        "magi_policy_cache",
        ["is_active"],
        unique=False,
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    op.drop_index("ix_magi_policy_cache_active", table_name="magi_policy_cache")
    op.drop_table("magi_policy_cache")
    op.drop_index(
        "ix_magi_councillor_replies_council_id",
        table_name="magi_councillor_replies",
    )
    op.drop_table("magi_councillor_replies")
    op.drop_table("magi_councils")
    op.drop_index("ix_magi_messages_thread_created_desc", table_name="magi_messages")
    op.drop_table("magi_messages")
    op.drop_table("magi_threads")
