"""governancea004constitutionamendments

Revision ID: governancea004
Revises: governancea003
Create Date: 2026-07-08 18:28:00

Add persistent constitution amendment challenges for Phase 10 Slice 10.A.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "governancea004"
down_revision: Union[str, None] = "governancea003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "constitution_amendments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("challenge_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposed_version_number", sa.Integer(), nullable=False),
        sa.Column("proposed_yaml_content", sa.Text(), nullable=False),
        sa.Column("proposed_json_content", sa.Text(), nullable=False),
        sa.Column("jws_signature", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("ratified_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending','signed','ratified','rejected','expired')",
            name="ck_constitution_amendments_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("challenge_id"),
    )
    op.create_index(
        "ix_constitution_amendments_challenge_id",
        "constitution_amendments",
        ["challenge_id"],
        unique=True,
    )
    op.create_index(
        "ix_constitution_amendments_status",
        "constitution_amendments",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_constitution_amendments_expires_at",
        "constitution_amendments",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_constitution_amendments_expires_at", table_name="constitution_amendments")
    op.drop_index("ix_constitution_amendments_status", table_name="constitution_amendments")
    op.drop_index("ix_constitution_amendments_challenge_id", table_name="constitution_amendments")
    op.drop_table("constitution_amendments")
