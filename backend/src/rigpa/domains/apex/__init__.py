"""rigpa.domains.apex — APEX privileged domain.

APEX is the kernel-privileged domain that owns the unified :class:`Intention`
model and the six :class:`Resource` balances (time, money, attention, compute,
knowledge, energy). Group C added the ORM stubs; Group F (this group) adds the
Protocol contracts and the query-service stub.

The public surface intentionally re-exports both the ORM models *and* the
Protocols. Non-APEX domains should import the Protocols (``ResourceProtocol``,
``IntentionQueryService``, ``ChangeApprovalProtocol``) rather than the ORM
classes, so APEX retains control of the privileged boundary.

See spec §6 (Group F) and ADRs 014/038/043 for the full domain contract.
"""

from __future__ import annotations

from rigpa.domains.apex.models import Intention, Resource
from rigpa.domains.apex.protocols import (
    ChangeApprovalProtocol,
    ChangeApprovalTier,
    IntentionQueryService,
    ResourceProtocol,
)
from rigpa.domains.apex.service import StubIntentionQueryService

__all__ = [
    "ChangeApprovalProtocol",
    "ChangeApprovalTier",
    "Intention",
    "IntentionQueryService",
    "Resource",
    "ResourceProtocol",
    "StubIntentionQueryService",
]
