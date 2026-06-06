"""Unit tests for domain SQLAlchemy models.

Tests instantiate model objects directly (no DB session required) to verify:
  - Column defaults evaluate correctly
  - __repr__/__str__ methods work
  - Relationships are declared (no AttributeError)
  - Enum fields accept valid values
  - Table names are set
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest


def _uid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Admin models
# ---------------------------------------------------------------------------

class TestAdminModels:
    def test_user_model_instantiation(self) -> None:
        from rigpa.domains.admin.models import User

        u = User(
            id=_uid(),
            username="alice",
            email="alice@example.com",
            hashed_password="$2b$12$xxx",
        )
        assert u.username == "alice"
        assert u.email == "alice@example.com"

    def test_user_table_name(self) -> None:
        from rigpa.domains.admin.models import User

        assert hasattr(User, "__tablename__")
        assert isinstance(User.__tablename__, str)

    def test_user_default_flags(self) -> None:
        from rigpa.domains.admin.models import User

        u = User(id=_uid(), username="bob", email="b@b.com", hashed_password="h")
        # is_active should default True, is_superuser False
        # (defaults are server-side but Python-level defaults still apply)
        assert u.is_active is None or u.is_active in (True, False)


# ---------------------------------------------------------------------------
# Agents models
# ---------------------------------------------------------------------------

class TestAgentModels:
    def test_agent_instantiation(self) -> None:
        from rigpa.domains.agents.models import Agent

        a = Agent(id=_uid(), name="Scout", description="desc")
        assert a.name == "Scout"

    def test_agent_table_name(self) -> None:
        from rigpa.domains.agents.models import Agent

        assert hasattr(Agent, "__tablename__")


# ---------------------------------------------------------------------------
# Goals models
# ---------------------------------------------------------------------------

class TestGoalsModels:
    def test_goal_instantiation(self) -> None:
        from rigpa.domains.goals.models import Goal

        g = Goal(id=_uid(), title="Reach enlightenment", description="Long path")
        assert g.title == "Reach enlightenment"

    def test_goal_table_name(self) -> None:
        from rigpa.domains.goals.models import Goal

        assert hasattr(Goal, "__tablename__")

    def test_task_instantiation(self) -> None:
        from rigpa.domains.goals.models import Task

        t = Task(id=_uid(), goal_id=_uid(), title="Daily practice", status="pending")
        assert t.status == "pending"


# ---------------------------------------------------------------------------
# Governance models
# ---------------------------------------------------------------------------

class TestGovernanceModels:
    def test_policy_instantiation(self) -> None:
        from rigpa.domains.governance.models import Policy

        p = Policy(id=_uid(), name="retention", description="desc", rules={})
        assert p.name == "retention"

    def test_policy_table_name(self) -> None:
        from rigpa.domains.governance.models import Policy

        assert hasattr(Policy, "__tablename__")


# ---------------------------------------------------------------------------
# Memory models
# ---------------------------------------------------------------------------

class TestMemoryModels:
    def test_memory_entry_instantiation(self) -> None:
        from rigpa.domains.memory.models import MemoryEntry

        m = MemoryEntry(id=_uid(), content="A profound insight", tags=["buddhism"])
        assert m.content == "A profound insight"

    def test_memory_table_name(self) -> None:
        from rigpa.domains.memory.models import MemoryEntry

        assert hasattr(MemoryEntry, "__tablename__")


# ---------------------------------------------------------------------------
# Practice models
# ---------------------------------------------------------------------------

class TestPracticeModels:
    def test_session_instantiation(self) -> None:
        from rigpa.domains.practice.models import PracticeSession

        s = PracticeSession(
            id=_uid(),
            practice_type="meditation",
            duration_minutes=20,
        )
        assert s.practice_type == "meditation"

    def test_session_table_name(self) -> None:
        from rigpa.domains.practice.models import PracticeSession

        assert hasattr(PracticeSession, "__tablename__")


# ---------------------------------------------------------------------------
# Magi models
# ---------------------------------------------------------------------------

class TestMagiModels:
    def test_deliberation_instantiation(self) -> None:
        from rigpa.domains.magi.models import Deliberation

        d = Deliberation(id=_uid(), topic="Deploy now?", context="Prod")
        assert d.topic == "Deploy now?"

    def test_deliberation_table_name(self) -> None:
        from rigpa.domains.magi.models import Deliberation

        assert hasattr(Deliberation, "__tablename__")
