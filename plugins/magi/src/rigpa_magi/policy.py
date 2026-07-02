"""Mock governance port for the Magi council sandbox (Slice 5.3).

Mock port per reconciliation D4/Q2: no Cedar, no constitution-signing, no
real enforcement in this slice. :class:`PolicyDecision` defines the seam
that later fan-out (Slice 5.5) routes through; the real backend
(constitution-signing *or* Cedar) implements this Protocol in Slice 5.8
without changing the contract.

The port is deliberately governance-neutral: it takes the immutable
:class:`~rigpa_magi.schemas.CouncilRequest` and the audited
:class:`~rigpa_magi.sandbox.SanitisedInput` and returns a
:class:`PolicyVerdict`. The allow/deny decision lives here — the sanitiser
only strips and counts injection markers, it never rejects.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from rigpa_magi.sandbox import SanitisedInput
    from rigpa_magi.schemas import CouncilRequest


class PolicyVerdict(BaseModel):
    """The outcome of a :class:`PolicyDecision` evaluation.

    Frozen value object so a verdict can be cached and attached to an
    audit record without risk of later mutation.
    """

    model_config = ConfigDict(frozen=True)

    allowed: bool
    reason: str = ""
    policy_version: str | None = None


@runtime_checkable
class PolicyDecision(Protocol):
    """The governance seam gating council fan-out.

    ``@runtime_checkable`` so the kernel and tests can assert structural
    conformance (``isinstance(obj, PolicyDecision)``) without importing a
    concrete backend. The real backend arrives in Slice 5.8.
    """

    async def evaluate(self, request: CouncilRequest, sanitised: SanitisedInput) -> PolicyVerdict:
        """Decide whether ``request`` may proceed given its ``sanitised`` input."""
        ...


class AllowAllPolicy:
    """In-memory mock policy that permits every request (D4/Q2).

    Ships as the default so the sandbox is exercisable end-to-end before
    real governance lands. It carries no enforcement logic — deny paths are
    proven by test doubles only until Slice 5.8.
    """

    async def evaluate(self, request: CouncilRequest, sanitised: SanitisedInput) -> PolicyVerdict:
        """Allow every request; the real allow/deny logic lands in Slice 5.8."""
        del request, sanitised
        return PolicyVerdict(allowed=True, reason="allow-all mock", policy_version="mock-0")
