"""magi_a00001_initial — empty initial Magi migration.

Revision naming follows ADR-022:

    <plugin>_<hex6-12>_<slug>

Slice 5.1 ships an empty upgrade/downgrade so ``alembic upgrade head``
and ``alembic downgrade base`` cleanly round-trip on a fresh database.
The persistence tables slice (5.9) will populate the pair with any
Magi-owned tables. ADR-007 forbids ForeignKey constraints targeting other
plugins' tables — use logical UUID references instead.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

# Alembic identifiers ------------------------------------------------------
revision: str = "magi_a00001_initial"
down_revision: str | None = None
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    """No-op initial revision. Slice 5.9 will replace with real DDL."""
    return None


def downgrade() -> None:
    """No-op inverse of :py:func:`upgrade`."""
    return None
