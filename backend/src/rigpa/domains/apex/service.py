"""rigpa.domains.apex.service — APEX service stubs (Group F — Slice 1.F1).

Phase 1 provides only thin async stubs that conform to the
:class:`rigpa.domains.apex.protocols.IntentionQueryService` Protocol. Real
querying logic against the ``intentions`` table lands in Phase 2 when APEX
becomes wired to the kernel event bus and resource ledger.

The stub deliberately raises ``NotImplementedError`` rather than returning
empty lists so that downstream domains who accidentally pick up the stub in
production fail loudly instead of silently treating every Intention as absent.
"""

from __future__ import annotations

from typing import Any

__all__ = ["StubIntentionQueryService"]


class StubIntentionQueryService:
    """Phase-1 stub for :class:`IntentionQueryService`.

    Conforms structurally to the Protocol so ``isinstance(svc,
    IntentionQueryService)`` passes; every method raises
    ``NotImplementedError`` until Phase 2 wires real DB queries.
    """

    async def get_by_id(self, intention_id: str) -> Any:
        raise NotImplementedError(
            "StubIntentionQueryService.get_by_id is a Phase-1 placeholder; "
            "real query implementation lands in Phase 2."
        )

    async def list_by_domain(self, domain: str) -> list[Any]:
        raise NotImplementedError(
            "StubIntentionQueryService.list_by_domain is a Phase-1 placeholder; "
            "real query implementation lands in Phase 2."
        )

    async def list_active(self) -> list[Any]:
        raise NotImplementedError(
            "StubIntentionQueryService.list_active is a Phase-1 placeholder; "
            "real query implementation lands in Phase 2."
        )
