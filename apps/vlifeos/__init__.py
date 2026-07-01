"""apps.vlifeos — VLifeOS minimal scaffold (Slice 1.G2, ADR-040).

Phase 1 only exposes the package and a stub ``TwinStateSnapshotService``;
real wiring against Biolink, APEX, gnosis, and magi lands in later phases.
"""

from __future__ import annotations

from apps.vlifeos.snapshot import TwinStateSnapshotService

__all__ = ["TwinStateSnapshotService"]
