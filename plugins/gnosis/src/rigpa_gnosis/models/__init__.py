"""Declarative ORM models for the Gnosis plugin.

Slice 4.4 introduces this package so pipeline nodes can persist rows via
SQLAlchemy relationships instead of the raw-SQL escape hatch Slice 4.3
used inside ``pipeline/nodes/scope.py``. The migration
``gnosis_a00002_research_tables`` remains the source of truth for column
shape; these models are a typed façade over it (same names, same types).

Only :class:`ResearchThread` and :class:`ResearchStage` live here today.
Later slices (memory upserts in 4.5+, SYNTHESIZE artifacts in 4.6+) will
add sibling models as their tables land.
"""

from __future__ import annotations

from rigpa_gnosis.models.research import ResearchStage, ResearchThread

__all__ = ["ResearchStage", "ResearchThread"]
