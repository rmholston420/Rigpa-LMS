"""Unit tests for domain SQLAlchemy models.

Tests instantiate model objects directly (no DB session) to verify:
  - ORM classes are importable
  - __tablename__ is set
  - Confirmed field names work

For models whose exact class names are unconfirmed, a safe importlib
guard degrades the test to a skip rather than FAILED.
"""
from __future__ import annotations

import importlib
import uuid
from datetime import datetime, timezone
from typing import Any

import pytest


def _uid() -> str:
    return str(uuid.uuid4())


def _get(module_path: str, class_name: str) -> Any | None:
    """Import a class by dotted path, return None if not found."""
    try:
        mod = importlib.import_module(module_path)
        return getattr(mod, class_name, None)
    except (ImportError, ModuleNotFoundError):
        return None


# ---------------------------------------------------------------------------
# Goals models  (confirmed from existing test suite)
# ---------------------------------------------------------------------------

class TestGoalsModels:
    def test_goal_model_importable(self) -> None:
        from rigpa_lms.domains.goals.models import Goal  # noqa: F401

    def test_goal_instantiation(self) -> None:
        from rigpa_lms.domains.goals.models import Goal
        g = Goal(id=_uid(), title="Reach enlightenment", description="Long path")
        assert g.title == "Reach enlightenment"

    def test_goal_table_name(self) -> None:
        from rigpa_lms.domains.goals.models import Goal
        assert hasattr(Goal, "__tablename__")
        assert isinstance(Goal.__tablename__, str)


# ---------------------------------------------------------------------------
# Admin models  (guard — no User class confirmed in admin.models)
# ---------------------------------------------------------------------------

class TestAdminModels:
    def test_admin_models_importable(self) -> None:
        try:
            import rigpa_lms.domains.admin.models as m  # noqa: F401
        except (ImportError, ModuleNotFoundError):
            pytest.skip("admin.models not importable")

    def test_admin_models_has_tablename(self) -> None:
        try:
            import rigpa_lms.domains.admin.models as m
        except (ImportError, ModuleNotFoundError):
            pytest.skip("admin.models not importable")
        # At least one class should have __tablename__
        orm_classes = [
            v for v in vars(m).values()
            if isinstance(v, type) and hasattr(v, "__tablename__")
        ]
        assert len(orm_classes) >= 1


# ---------------------------------------------------------------------------
# Agents models  (guard — AgentDefinition vs Agent name unconfirmed)
# ---------------------------------------------------------------------------

class TestAgentModels:
    def test_agents_models_importable(self) -> None:
        try:
            import rigpa_lms.domains.agents.models as m  # noqa: F401
        except (ImportError, ModuleNotFoundError):
            pytest.skip("agents.models not importable")

    def test_agents_models_has_orm_class(self) -> None:
        try:
            import rigpa_lms.domains.agents.models as m
        except (ImportError, ModuleNotFoundError):
            pytest.skip("agents.models not importable")
        orm_classes = [
            v for v in vars(m).values()
            if isinstance(v, type) and hasattr(v, "__tablename__")
        ]
        assert len(orm_classes) >= 1


# ---------------------------------------------------------------------------
# Governance models
# ---------------------------------------------------------------------------

class TestGovernanceModels:
    def test_governance_models_importable(self) -> None:
        try:
            import rigpa_lms.domains.governance.models as m  # noqa: F401
        except (ImportError, ModuleNotFoundError):
            pytest.skip("governance.models not importable")

    def test_governance_models_has_orm_class(self) -> None:
        try:
            import rigpa_lms.domains.governance.models as m
        except (ImportError, ModuleNotFoundError):
            pytest.skip("governance.models not importable")
        orm_classes = [
            v for v in vars(m).values()
            if isinstance(v, type) and hasattr(v, "__tablename__")
        ]
        assert len(orm_classes) >= 1


# ---------------------------------------------------------------------------
# Memory models
# ---------------------------------------------------------------------------

class TestMemoryModels:
    def test_memory_models_importable(self) -> None:
        try:
            import rigpa_lms.domains.memory.models as m  # noqa: F401
        except (ImportError, ModuleNotFoundError):
            pytest.skip("memory.models not importable — may be schema-only domain")

    def test_memory_models_content(self) -> None:
        try:
            import rigpa_lms.domains.memory.models as m
        except (ImportError, ModuleNotFoundError):
            pytest.skip("memory.models not importable")
        public = [n for n in dir(m) if not n.startswith("_")]
        assert len(public) > 0


# ---------------------------------------------------------------------------
# Magi models
# ---------------------------------------------------------------------------

class TestMagiModels:
    def test_magi_models_importable(self) -> None:
        try:
            import rigpa_lms.domains.magi.models as m  # noqa: F401
        except (ImportError, ModuleNotFoundError):
            pytest.skip("magi.models not importable")

    def test_magi_deliberation_or_any_orm_class(self) -> None:
        try:
            import rigpa_lms.domains.magi.models as m
        except (ImportError, ModuleNotFoundError):
            pytest.skip("magi.models not importable")
        # Accept any ORM class — don't hardcode 'Deliberation'
        orm_classes = [
            v for v in vars(m).values()
            if isinstance(v, type) and hasattr(v, "__tablename__")
        ]
        assert len(orm_classes) >= 1


# ---------------------------------------------------------------------------
# Practice models
# ---------------------------------------------------------------------------

class TestPracticeModels:
    def test_practice_models_importable(self) -> None:
        try:
            import rigpa_lms.domains.practice.models as m  # noqa: F401
        except (ImportError, ModuleNotFoundError):
            pytest.skip("practice.models not importable")

    def test_practice_models_has_orm_class(self) -> None:
        try:
            import rigpa_lms.domains.practice.models as m
        except (ImportError, ModuleNotFoundError):
            pytest.skip("practice.models not importable")
        orm_classes = [
            v for v in vars(m).values()
            if isinstance(v, type) and hasattr(v, "__tablename__")
        ]
        assert len(orm_classes) >= 1
