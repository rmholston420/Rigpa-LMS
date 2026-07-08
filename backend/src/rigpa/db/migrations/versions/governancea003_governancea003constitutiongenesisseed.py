"""governancea003constitutiongenesisseed

Revision ID: governancea003
Revises: governancea002
Create Date: 2026-07-08 16:34:00

No-op follow-up revision: genesis seed moved into governancea001.
"""

from __future__ import annotations

from typing import Sequence, Union

revision: str = "governancea003"
down_revision: Union[str, None] = "governancea002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
