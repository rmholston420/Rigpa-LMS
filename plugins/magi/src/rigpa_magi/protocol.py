"""The ``ModelCouncilProtocol`` seam for the Magi council orchestrator.

Slice 5.2 freezes the public seam; the concrete orchestrator implementing
it lands in Slice 5.5. Kept ``@runtime_checkable`` so the kernel and tests
can assert structural conformance without importing the implementation
(ADR-007: events-only cross-plugin coupling).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from rigpa_magi.schemas import (
        CouncillorClaim,
        CouncilRequest,
        CouncilResolution,
        ResolutionStrategy,
    )


@runtime_checkable
class ModelCouncilProtocol(Protocol):
    """The council orchestration seam consumed across slices 5.4–5.5."""

    async def fan_out(self, request: CouncilRequest) -> list[CouncillorClaim]:
        """Fan a request out to the selected councillors, return their claims."""
        ...

    async def resolve(
        self, claims: list[CouncillorClaim], strategy: ResolutionStrategy
    ) -> CouncilResolution:
        """Reconcile councillor claims into a single resolution via ``strategy``."""
        ...

    async def stream_response(self, resolution: CouncilResolution) -> AsyncIterator[str]:
        """Stream the resolved content back to the caller.

        5.5 implements via chunking a completed ``LLMResponse.content`` — no
        native token stream, per reconciliation D5.
        """
        ...
