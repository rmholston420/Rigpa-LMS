"""governancea002constitutionversionscontractfix

Revision ID: governancea002
Revises: governancea001
Create Date: 2026-07-08 16:28:00

No-op follow-up revision: governancea001 already creates the finalized
constitutionversions contract.
"""

from __future__ import annotations

from typing import Sequence, Union

revision: str = "governancea002"
down_revision: Union[str, None] = "governancea001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
