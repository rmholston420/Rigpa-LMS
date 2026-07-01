"""Gnosis research pipeline — Phase 4 slices 4.3–4.8.

Stages: ``SCOPE → SEARCH → SYNTHESIZE → VALIDATE → CRITIQUE → DELIVER``
(see ``phase-04-gnosis-plugin.md`` §4). Slice 4.3 wires the first stage.

See ``pipeline/README.md`` for the naming discipline distinguishing this
pipeline from the ADR-030 platform-wide six-stage epistemic pipeline.
"""

from __future__ import annotations

from rigpa_gnosis.pipeline.schemas import ResearchScope
from rigpa_gnosis.pipeline.state import GnosisState, new_initial_state

__all__ = ["GnosisState", "ResearchScope", "new_initial_state"]
