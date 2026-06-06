"""Unit tests for domain schemas, models, and pure helpers.

These tests import schema/model classes and exercise their validation,
default values, field constraints, and any pure-logic methods.
No DB sessions, no HTTP clients, no external services.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uid() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Auth domain schemas
# ---------------------------------------------------------------------------

class TestAuthSchemas:
    def test_token_response_fields(self) -> None:
        from rigpa.domains.auth.schemas import TokenResponse

        t = TokenResponse(access_token="abc.def.ghi", token_type="bearer", expires_in=3600)
        assert t.access_token == "abc.def.ghi"
        assert t.token_type == "bearer"
        assert t.expires_in == 3600

    def test_login_request_required_fields(self) -> None:
        from rigpa.domains.auth.schemas import LoginRequest

        lr = LoginRequest(username="admin", password="secret")
        assert lr.username == "admin"
        assert lr.password == "secret"

    def test_login_request_missing_username_raises(self) -> None:
        from pydantic import ValidationError
        from rigpa.domains.auth.schemas import LoginRequest

        with pytest.raises(ValidationError):
            LoginRequest(password="x")  # type: ignore[call-arg]

    def test_refresh_request_has_token(self) -> None:
        from rigpa.domains.auth.schemas import RefreshRequest

        r = RefreshRequest(refresh_token="tok")
        assert r.refresh_token == "tok"


# ---------------------------------------------------------------------------
# Admin domain schemas
# ---------------------------------------------------------------------------

class TestAdminSchemas:
    def test_user_create_schema(self) -> None:
        from rigpa.domains.admin.schemas import UserCreate

        u = UserCreate(username="alice", email="alice@example.com", password="pw123")
        assert u.username == "alice"
        assert u.email == "alice@example.com"

    def test_user_update_schema_all_optional(self) -> None:
        from rigpa.domains.admin.schemas import UserUpdate

        # All fields optional — empty update is valid
        u = UserUpdate()
        assert u.username is None
        assert u.email is None

    def test_user_read_schema(self) -> None:
        from rigpa.domains.admin.schemas import UserRead

        now = _utcnow()
        u = UserRead(
            id=_uid(),
            username="bob",
            email="bob@example.com",
            is_active=True,
            is_superuser=False,
            created_at=now,
        )
        assert u.is_active is True
        assert u.is_superuser is False

    def test_user_read_defaults(self) -> None:
        from rigpa.domains.admin.schemas import UserRead

        u = UserRead(
            id=_uid(),
            username="carol",
            email="carol@example.com",
            created_at=_utcnow(),
        )
        assert u.is_active is True
        assert u.is_superuser is False


# ---------------------------------------------------------------------------
# Agents domain schemas
# ---------------------------------------------------------------------------

class TestAgentSchemas:
    def test_agent_create_minimal(self) -> None:
        from rigpa.domains.agents.schemas import AgentCreate

        a = AgentCreate(name="HelperBot", description="A test agent")
        assert a.name == "HelperBot"

    def test_agent_read_has_id(self) -> None:
        from rigpa.domains.agents.schemas import AgentRead

        a = AgentRead(
            id=_uid(),
            name="HelperBot",
            description="desc",
            created_at=_utcnow(),
        )
        assert isinstance(a.id, str)

    def test_agent_update_all_optional(self) -> None:
        from rigpa.domains.agents.schemas import AgentUpdate

        u = AgentUpdate()
        assert u.name is None


# ---------------------------------------------------------------------------
# Dashboard domain schemas
# ---------------------------------------------------------------------------

class TestDashboardSchemas:
    def test_dashboard_read_has_id(self) -> None:
        from rigpa.domains.dashboard.schemas import DashboardRead

        d = DashboardRead(id=_uid(), title="Main", created_at=_utcnow())
        assert d.title == "Main"

    def test_widget_create(self) -> None:
        from rigpa.domains.dashboard.schemas import WidgetCreate

        w = WidgetCreate(dashboard_id=_uid(), widget_type="chart", config={"metric": "goals"})
        assert w.widget_type == "chart"
        assert w.config["metric"] == "goals"


# ---------------------------------------------------------------------------
# Gnosis domain schemas
# ---------------------------------------------------------------------------

class TestGnosisSchemas:
    def test_document_create(self) -> None:
        from rigpa.domains.gnosis.schemas import DocumentCreate

        d = DocumentCreate(title="The Nature of Mind", content="Deep text here.", source="manual")
        assert d.title == "The Nature of Mind"
        assert d.source == "manual"

    def test_document_read(self) -> None:
        from rigpa.domains.gnosis.schemas import DocumentRead

        d = DocumentRead(
            id=_uid(),
            title="Title",
            content="Content",
            source="upload",
            created_at=_utcnow(),
        )
        assert isinstance(d.id, str)

    def test_search_request_defaults(self) -> None:
        from rigpa.domains.gnosis.schemas import SearchRequest

        r = SearchRequest(query="consciousness")
        assert r.query == "consciousness"
        # top_k should have a sensible default
        assert r.top_k >= 1


# ---------------------------------------------------------------------------
# Governance domain schemas
# ---------------------------------------------------------------------------

class TestGovernanceSchemas:
    def test_policy_create(self) -> None:
        from rigpa.domains.governance.schemas import PolicyCreate

        p = PolicyCreate(name="data-retention", description="Keep data 90 days", rules={})
        assert p.name == "data-retention"

    def test_policy_read_has_id(self) -> None:
        from rigpa.domains.governance.schemas import PolicyRead

        p = PolicyRead(
            id=_uid(),
            name="data-retention",
            description="desc",
            rules={},
            created_at=_utcnow(),
        )
        assert isinstance(p.id, str)


# ---------------------------------------------------------------------------
# Magi domain schemas
# ---------------------------------------------------------------------------

class TestMagiSchemas:
    def test_deliberation_create(self) -> None:
        from rigpa.domains.magi.schemas import DeliberationCreate

        d = DeliberationCreate(topic="Should we deploy?", context="Production system")
        assert d.topic == "Should we deploy?"

    def test_deliberation_read(self) -> None:
        from rigpa.domains.magi.schemas import DeliberationRead

        d = DeliberationRead(
            id=_uid(),
            topic="topic",
            context="ctx",
            verdict=None,
            created_at=_utcnow(),
        )
        assert d.verdict is None


# ---------------------------------------------------------------------------
# Memory domain schemas
# ---------------------------------------------------------------------------

class TestMemorySchemas:
    def test_memory_entry_create(self) -> None:
        from rigpa.domains.memory.schemas import MemoryEntryCreate

        m = MemoryEntryCreate(content="I learned about emptiness", tags=["dharma", "insight"])
        assert "dharma" in m.tags

    def test_memory_entry_read(self) -> None:
        from rigpa.domains.memory.schemas import MemoryEntryRead

        m = MemoryEntryRead(
            id=_uid(),
            content="content",
            tags=[],
            created_at=_utcnow(),
        )
        assert isinstance(m.id, str)

    def test_memory_search_request(self) -> None:
        from rigpa.domains.memory.schemas import MemorySearchRequest

        r = MemorySearchRequest(query="dharma", limit=5)
        assert r.query == "dharma"
        assert r.limit == 5


# ---------------------------------------------------------------------------
# Practice domain schemas
# ---------------------------------------------------------------------------

class TestPracticeSchemas:
    def test_session_create(self) -> None:
        from rigpa.domains.practice.schemas import PracticeSessionCreate

        s = PracticeSessionCreate(
            practice_type="meditation",
            duration_minutes=30,
            notes="Good focus today",
        )
        assert s.practice_type == "meditation"
        assert s.duration_minutes == 30

    def test_session_read(self) -> None:
        from rigpa.domains.practice.schemas import PracticeSessionRead

        s = PracticeSessionRead(
            id=_uid(),
            practice_type="yoga",
            duration_minutes=45,
            notes=None,
            created_at=_utcnow(),
        )
        assert s.notes is None


# ---------------------------------------------------------------------------
# Integrations domain schemas
# ---------------------------------------------------------------------------

class TestIntegrationsSchemas:
    def test_integration_create(self) -> None:
        from rigpa.domains.integrations.schemas import IntegrationCreate

        i = IntegrationCreate(provider="github", credentials={"token": "ghp_xxx"})
        assert i.provider == "github"

    def test_integration_read(self) -> None:
        from rigpa.domains.integrations.schemas import IntegrationRead

        i = IntegrationRead(
            id=_uid(),
            provider="github",
            is_active=True,
            created_at=_utcnow(),
        )
        assert i.is_active is True

    def test_webhook_payload_has_event(self) -> None:
        from rigpa.domains.integrations.schemas import WebhookPayload

        w = WebhookPayload(event="push", payload={"ref": "main"})
        assert w.event == "push"
