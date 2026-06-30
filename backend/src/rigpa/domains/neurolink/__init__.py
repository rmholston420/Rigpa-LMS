"""rigpa.domains.neurolink — Neurolink domain (Phase 3 owner).

Phase 1 ships only the import surface for the hardware adapter layer so
that downstream modules (and tests) can rely on the path existing without
pulling in the Phase 3 BLE / DSP pipeline. See ADR-020.
"""

from __future__ import annotations
