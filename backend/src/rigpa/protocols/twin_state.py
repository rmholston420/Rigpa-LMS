"""rigpa.protocols.twin_state — TwinStateSnapshot (Slice 1.G2, ADR-040).

The :class:`TwinStateSnapshot` is the canonical read-only state surface that
VLifeOS and any Tier 3 application sees. Phase 1 ships a structural stub: all
seven axes are open ``dict[str, Any]`` so producers can populate them
incrementally; later phases tighten the inner shape per axis once each
domain's projection contract stabilises.

Axes
----
* ``biological``    — Biolink-derived signals (EEG features, HRV, sleep proxies)
* ``cognitive``     — magi recent decisions, attention proxies
* ``contemplative`` — :class:`rigpa.protocols.meditation.MeditationState` plus
  ontology categories
* ``epistemic``     — gnosis confidence / uncertainty maps
* ``intentional``   — APEX Intention rows with target trajectories
* ``resources``     — APEX resource balances (the six canonical kinds)
* ``developmental`` — long-horizon trend projections
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

__all__ = ["TwinStateSnapshot"]


class TwinStateSnapshot(BaseModel):
    """Canonical read-only state surface for VLifeOS and Tier 3 apps (ADR-040).

    All seven axes default to empty dicts so callers can construct an empty
    snapshot in tests. ``extra="forbid"`` keeps the axis list closed; new
    axes must be added here, not at the call site.
    """

    model_config = ConfigDict(extra="forbid")

    biological: dict[str, Any] = Field(default_factory=dict)
    cognitive: dict[str, Any] = Field(default_factory=dict)
    contemplative: dict[str, Any] = Field(default_factory=dict)
    epistemic: dict[str, Any] = Field(default_factory=dict)
    intentional: dict[str, Any] = Field(default_factory=dict)
    resources: dict[str, Any] = Field(default_factory=dict)
    developmental: dict[str, Any] = Field(default_factory=dict)
