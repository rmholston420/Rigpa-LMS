"""rigpa.domains.apex.protocols — APEX domain Protocols (Group F — Slice 1.F1).

Defines the structural-typing contracts that other domains program against when
interacting with APEX. Three Protocols are exported:

* :class:`ResourceProtocol` — formal resource abstraction across the six kinds
  (time, money, attention, compute, knowledge, energy). ADR-038.
* :class:`IntentionQueryService` — read-only Intention access for non-APEX
  domains. ADR-014.
* :class:`ChangeApprovalProtocol` — three-tier mutation gate for Intentions.
  ADR-043.

Plus the :class:`ChangeApprovalTier` enum (the three tiers themselves).

Naming note
-----------
The spec calls the resource Protocol simply ``Resource``. We expose it here as
:class:`ResourceProtocol` to avoid colliding with the existing
:class:`rigpa.domains.apex.models.Resource` SQLAlchemy ORM model that backs the
``resources`` table (added Group C). The Protocol describes structural shape;
the ORM model is a persistent row — they intentionally live side by side. A
``Resource = ResourceProtocol`` alias is also exported so spec-literal imports
``from rigpa.domains.apex.protocols import Resource`` continue to work.

All Protocols are :func:`runtime_checkable` so ``isinstance()`` works against
duck-typed adapters in tests.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Protocol, runtime_checkable

__all__ = [
    "ChangeApprovalProtocol",
    "ChangeApprovalTier",
    "IntentionQueryService",
    "Resource",
    "ResourceProtocol",
]


class ChangeApprovalTier(str, Enum):
    """Three-tier approval protocol for Intention mutations (ADR-043).

    Tier semantics:

    * ``AUTONOMOUS`` — domain may mutate the Intention without human gating
      (still emits an ``intention.approved`` event for audit).
    * ``HUMAN_REVIEW`` — proposal is queued for asynchronous human review; the
      mutation applies only after approval.
    * ``HUMAN_REQUIRED`` — proposal blocks on synchronous human approval; no
      autonomous fall-through.
    """

    AUTONOMOUS = "AUTONOMOUS"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    HUMAN_REQUIRED = "HUMAN_REQUIRED"


@runtime_checkable
class ResourceProtocol(Protocol):
    """Formal resource abstraction across all six resource kinds (ADR-038).

    Implementations are not required to inherit from this Protocol — any object
    with the matching attributes and methods satisfies ``isinstance()`` thanks
    to ``@runtime_checkable``.
    """

    kind: str  # time | money | attention | compute | knowledge | energy
    current_balance: float
    unit: str

    def can_allocate(self, amount: float) -> bool: ...

    def allocate(self, amount: float, intent: str) -> None: ...

    def replenish(self, amount: float) -> None: ...


# Spec-literal alias. The spec calls the Protocol simply ``Resource``; we keep
# that name available while the canonical export remains ``ResourceProtocol``
# to avoid clashing with the ``apex.models.Resource`` ORM class.
Resource = ResourceProtocol


@runtime_checkable
class IntentionQueryService(Protocol):
    """Read-only access to Intention rows for non-APEX domains (ADR-014).

    Non-APEX domains MUST go through this Protocol rather than importing the
    ``Intention`` ORM directly, so APEX retains control over which projections
    leak out of the privileged boundary.
    """

    async def get_by_id(self, intention_id: str) -> Any: ...

    async def list_by_domain(self, domain: str) -> list[Any]: ...

    async def list_active(self) -> list[Any]: ...


@runtime_checkable
class ChangeApprovalProtocol(Protocol):
    """Protocol for any domain proposing an Intention mutation (ADR-043).

    ``propose`` returns an ``approval_id`` string that the caller persists for
    later resolution. The three tiers gate how quickly ``resolve`` may be
    called by an autonomous policy versus a human reviewer.
    """

    async def propose(
        self,
        intention_id: str,
        delta: dict[str, Any],
        tier: ChangeApprovalTier,
    ) -> str:
        """Return ``approval_id`` for tracking."""
        ...

    async def resolve(self, approval_id: str, approved: bool) -> None: ...
