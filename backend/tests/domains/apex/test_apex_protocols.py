"""Tests for ``rigpa.domains.apex.protocols`` (Group F — Slice 1.F1)."""

from __future__ import annotations

from typing import Any

import pytest

from rigpa.domains.apex import (
    ChangeApprovalProtocol,
    ChangeApprovalTier,
    Intention,
    IntentionQueryService,
    ResourceProtocol,
    StubIntentionQueryService,
)
from rigpa.domains.apex.models import Resource as ResourceORM
from rigpa.domains.apex.protocols import Resource as ResourceAlias

pytestmark = pytest.mark.phase1


# ---------------------------------------------------------------------------
# ChangeApprovalTier enum
# ---------------------------------------------------------------------------


def test_change_approval_tier_has_exactly_three_values() -> None:
    members = list(ChangeApprovalTier)
    assert len(members) == 3
    assert {m.value for m in members} == {"AUTONOMOUS", "HUMAN_REVIEW", "HUMAN_REQUIRED"}


def test_change_approval_tier_is_str_enum() -> None:
    # ``str`` mixin is required so values serialise straight into JSON / DB
    assert isinstance(ChangeApprovalTier.AUTONOMOUS, str)
    assert ChangeApprovalTier.HUMAN_REVIEW == "HUMAN_REVIEW"


# ---------------------------------------------------------------------------
# ResourceProtocol
# ---------------------------------------------------------------------------


class _GoodResource:
    kind = "time"
    current_balance = 100.0
    unit = "minutes"

    def can_allocate(self, amount: float) -> bool:
        return self.current_balance >= amount

    def allocate(self, amount: float, intent: str) -> None:
        self.current_balance -= amount

    def replenish(self, amount: float) -> None:
        self.current_balance += amount


class _MissingCanAllocate:
    kind = "money"
    current_balance = 0.0
    unit = "USD"

    def allocate(self, amount: float, intent: str) -> None: ...
    def replenish(self, amount: float) -> None: ...


def test_resource_protocol_accepts_full_duck_type() -> None:
    assert isinstance(_GoodResource(), ResourceProtocol)


def test_resource_protocol_rejects_missing_method() -> None:
    assert not isinstance(_MissingCanAllocate(), ResourceProtocol)


def test_resource_alias_points_to_protocol() -> None:
    # Spec-literal alias preserved for
    # ``from rigpa.domains.apex.protocols import Resource``
    assert ResourceAlias is ResourceProtocol


def test_resource_protocol_is_distinct_from_resource_orm() -> None:
    # The Protocol must not be conflated with the SQLAlchemy ORM row class
    assert ResourceProtocol is not ResourceORM


# ---------------------------------------------------------------------------
# IntentionQueryService Protocol
# ---------------------------------------------------------------------------


class _FullQueryService:
    async def get_by_id(self, intention_id: str) -> Any:  # noqa: D401
        return None

    async def list_by_domain(self, domain: str) -> list[Any]:
        return []

    async def list_active(self) -> list[Any]:
        return []


class _PartialQueryService:
    async def get_by_id(self, intention_id: str) -> Any:
        return None


def test_intention_query_service_accepts_full_implementation() -> None:
    assert isinstance(_FullQueryService(), IntentionQueryService)


def test_intention_query_service_rejects_partial_implementation() -> None:
    assert not isinstance(_PartialQueryService(), IntentionQueryService)


def test_stub_query_service_conforms_to_protocol() -> None:
    assert isinstance(StubIntentionQueryService(), IntentionQueryService)


@pytest.mark.asyncio
async def test_stub_query_service_raises_not_implemented() -> None:
    svc = StubIntentionQueryService()
    with pytest.raises(NotImplementedError):
        await svc.get_by_id("nope")
    with pytest.raises(NotImplementedError):
        await svc.list_by_domain("apex")
    with pytest.raises(NotImplementedError):
        await svc.list_active()


# ---------------------------------------------------------------------------
# ChangeApprovalProtocol
# ---------------------------------------------------------------------------


class _FullChangeApprover:
    async def propose(
        self,
        intention_id: str,
        delta: dict[str, Any],
        tier: ChangeApprovalTier,
    ) -> str:
        return "approval-123"

    async def resolve(self, approval_id: str, approved: bool) -> None:
        return None


class _PartialChangeApprover:
    async def propose(
        self,
        intention_id: str,
        delta: dict[str, Any],
        tier: ChangeApprovalTier,
    ) -> str:
        return "approval-123"


def test_change_approval_protocol_accepts_full_implementation() -> None:
    assert isinstance(_FullChangeApprover(), ChangeApprovalProtocol)


def test_change_approval_protocol_rejects_partial_implementation() -> None:
    assert not isinstance(_PartialChangeApprover(), ChangeApprovalProtocol)


# ---------------------------------------------------------------------------
# Intention ORM symbol re-export sanity
# ---------------------------------------------------------------------------


def test_intention_orm_is_reexported_from_apex_package() -> None:
    # Imported above; just confirm it is the canonical model class.
    from rigpa.domains.apex.models import Intention as _Intention

    assert Intention is _Intention
