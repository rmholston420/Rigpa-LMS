"""apps.vlifeos.snapshot — VLifeOS snapshot service stub (Slice 1.G2).

Phase 1 stub. The real implementation will read from Biolink, APEX, gnosis,
and magi projections to assemble a :class:`TwinStateSnapshot`. Until then,
:meth:`TwinStateSnapshotService.current` raises ``NotImplementedError`` so
accidental production wiring fails loudly.
"""

from __future__ import annotations

from rigpa.protocols.twin_state import TwinStateSnapshot

__all__ = ["TwinStateSnapshotService"]


class TwinStateSnapshotService:
    """Phase-1 stub that assembles a :class:`TwinStateSnapshot`.

    Methods raise ``NotImplementedError`` until the cross-domain projections
    land in Phase 2+.
    """

    async def current(self) -> TwinStateSnapshot:
        raise NotImplementedError(
            "TwinStateSnapshotService.current is a Phase-1 stub; real "
            "assembly logic lands once Biolink, APEX, gnosis, and magi "
            "projections are wired."
        )

    def empty(self) -> TwinStateSnapshot:
        """Return an empty snapshot — useful for type-checking call sites."""
        return TwinStateSnapshot()
