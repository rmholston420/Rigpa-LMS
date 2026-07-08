"""governancea001constitutionversions

Revision ID: governancea001
Revises: magi_5_9_persistence
Create Date: 2026-07-08 16:16:42.593494

"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic
revision: str = "governancea001"
down_revision: Union[str, None] = "magi_5_9_persistence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[5]


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def upgrade() -> None:
    op.create_table(
        "constitutionversions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("parent_version_number", sa.Integer(), nullable=True),
        sa.Column("yaml_path", sa.Text(), nullable=False),
        sa.Column("json_path", sa.Text(), nullable=False),
        sa.Column("sig_path", sa.Text(), nullable=False),
        sa.Column("ratified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ratified_by", sa.Text(), nullable=False),
        sa.Column("yaml_content", sa.Text(), nullable=False),
        sa.Column("json_content", sa.Text(), nullable=False),
        sa.Column("sig_content", sa.Text(), nullable=False),
        sa.Column(
            "gutoe_axiom_refs",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "policies",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "cedar_policies",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("version_number > 0", name="ck_constitutionversions_version_number_gt_0"),
        sa.ForeignKeyConstraint(
            ["parent_version_number"],
            ["constitutionversions.version_number"],
            name="fk_constitutionversions_parent_version_number",
        ),
        sa.UniqueConstraint("version_number", name="uq_constitutionversions_version_number"),
    )

    op.create_index(
        "ix_constitutionversions_version_number",
        "constitutionversions",
        ["version_number"],
        unique=True,
    )

    repo_root = _repo_root()

    yaml_rel = "src/rigpa/domains/governance/constitution/versions/v0001.yaml"
    json_rel = "src/rigpa/domains/governance/constitution/versions/v0001.json"
    sig_rel = "src/rigpa/domains/governance/constitution/versions/v0001.sig"

    yaml_abs = repo_root / yaml_rel
    json_abs = repo_root / json_rel
    sig_abs = repo_root / sig_rel

    constitutionversions = sa.table(
        "constitutionversions",
        sa.column("version_number", sa.Integer()),
        sa.column("parent_version_number", sa.Integer()),
        sa.column("yaml_path", sa.Text()),
        sa.column("json_path", sa.Text()),
        sa.column("sig_path", sa.Text()),
        sa.column("ratified_at", sa.DateTime(timezone=True)),
        sa.column("ratified_by", sa.Text()),
        sa.column("yaml_content", sa.Text()),
        sa.column("json_content", sa.Text()),
        sa.column("sig_content", sa.Text()),
        sa.column("gutoe_axiom_refs", postgresql.JSONB(astext_type=sa.Text())),
        sa.column("policies", postgresql.JSONB(astext_type=sa.Text())),
        sa.column("cedar_policies", postgresql.JSONB(astext_type=sa.Text())),
    )

    op.execute(
        constitutionversions.insert().values(
            version_number=1,
            parent_version_number=None,
            yaml_path=yaml_rel,
            json_path=json_rel,
            sig_path=sig_rel,
            ratified_at=datetime(2026, 6, 30, 0, 0, 0, tzinfo=timezone.utc),
            ratified_by="genesis",
            yaml_content=_read_text(yaml_abs),
            json_content=_read_text(json_abs),
            sig_content=_read_text(sig_abs),
            gutoe_axiom_refs=[],
            policies={},
            cedar_policies=[],
        )
    )


def downgrade() -> None:
    op.drop_index("ix_constitutionversions_version_number", table_name="constitutionversions")
    op.drop_table("constitutionversions")
