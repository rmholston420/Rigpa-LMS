"""scaffold_a00001_initial — empty scaffold migration.

Revision naming follows ADR-022:

    <plugin>_<hex6-12>_<slug>

When forking:

1. Rename this file to ``<name>_<hex>_initial.py``.
2. Set ``revision = "<name>_<hex>_initial"``.
3. Populate ``upgrade()`` / ``downgrade()``. Keep them mirror-image so
   ``alembic downgrade base`` cleanly removes every table this revision
   creates (Slice 2.3 pattern).
4. Do NOT create ForeignKey constraints targeting other plugins' tables
   (ADR-007). Use logical UUID references instead.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

# Alembic identifiers ------------------------------------------------------
revision: str = "scaffold_a00001_initial"
down_revision: str | None = None
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    """No-op initial revision. Fork and replace with real DDL."""
    return None


def downgrade() -> None:
    """No-op inverse of :py:func:`upgrade`."""
    return None
