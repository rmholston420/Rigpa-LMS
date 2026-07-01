"""Phase 1 Group C — register_models() + kernel ORM contract.

These tests are pure import / metadata checks. No DB connection required.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

_MIGRATION_PATH = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "rigpa"
    / "db"
    / "migrations"
    / "versions"
    / "0001_kernel_bootstrap.py"
)


def _load_migration() -> ModuleType:
    """Import the kernel-bootstrap migration by path.

    Filename starts with a digit so it is not a legal dotted module path;
    Alembic loads revisions by file location, so we do the same here.
    """
    spec = importlib.util.spec_from_file_location(
        "_test_kernel_bootstrap", _MIGRATION_PATH
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

KERNEL_TABLES = {
    "intentions",
    "resources",
    "events_outbox",
    "event_subscriptions",
    "axioms",
    "secrets_meta",
}


@pytest.mark.phase1
class TestRegisterModels:
    """``register_models()`` populates Base.metadata and is idempotent."""

    def test_register_models_is_callable(self) -> None:
        from rigpa.db.registry import register_models

        assert callable(register_models)

    def test_register_models_populates_kernel_tables(self) -> None:
        from rigpa.db.registry import Base, register_models

        register_models()
        present = set(Base.metadata.tables)
        missing = KERNEL_TABLES - present
        assert not missing, f"register_models() missed: {missing}"

    def test_register_models_is_idempotent(self) -> None:
        from rigpa.db.registry import Base, register_models

        register_models()
        first = set(Base.metadata.tables)
        register_models()
        register_models()
        assert set(Base.metadata.tables) == first


@pytest.mark.phase1
class TestKernelOrmModels:
    """Each new ORM class exists with the columns the migration expects."""

    def test_intention_columns(self) -> None:
        from rigpa.domains.apex.models import Intention

        cols = {c.name for c in Intention.__table__.columns}
        assert {
            "id",
            "subject",
            "target_trajectory",
            "current_state",
            "time_horizon",
            "owning_domain",
            "change_approval_tier",
            "created_at",
            "updated_at",
        } <= cols

    def test_resource_columns(self) -> None:
        from rigpa.domains.apex.models import Resource

        cols = {c.name for c in Resource.__table__.columns}
        assert {
            "id",
            "kind",
            "current_balance",
            "unit",
            "meta",
            "created_at",
        } <= cols

    def test_events_outbox_columns(self) -> None:
        from rigpa.core.events.models import EventsOutbox

        cols = {c.name for c in EventsOutbox.__table__.columns}
        assert {
            "id",
            "stream",
            "payload",
            "schema_version",
            "created_at",
            "dispatched_at",
        } <= cols

    def test_event_subscriptions_uniqueness(self) -> None:
        from rigpa.core.events.models import EventSubscriptions

        cols = {c.name for c in EventSubscriptions.__table__.columns}
        assert {"id", "subscriber", "stream", "last_seen_id"} <= cols
        constraints = {
            tuple(sorted(c.columns.keys()))
            for c in EventSubscriptions.__table__.constraints
            if c.__class__.__name__ == "UniqueConstraint"
        }
        assert ("stream", "subscriber") in constraints

    def test_axiom_columns(self) -> None:
        from rigpa.domains.gutoe.models import Axiom

        cols = {c.name for c in Axiom.__table__.columns}
        assert {
            "id",
            "urn",
            "namespace",
            "slug",
            "version",
            "content",
            "created_at",
        } <= cols

    def test_secrets_meta_columns(self) -> None:
        from rigpa.core.secrets_meta_model import SecretsMeta

        cols = {c.name for c in SecretsMeta.__table__.columns}
        assert {"id", "key_name", "last_rotated_at", "checksum"} <= cols


@pytest.mark.phase1
class TestKernelBootstrapMigration:
    """The migration module is importable and chains off the prior head."""

    def test_migration_module_imports(self) -> None:
        mod = _load_migration()
        assert mod.revision == "0001_kernel_bootstrap"

    def test_migration_chains_off_initial_schema(self) -> None:
        mod = _load_migration()
        # Spec deviation: the new repo already had ``b0a322677f34_initial_schema``
        # as the historical head, so this migration is chained rather than
        # being the new genesis. See the module docstring.
        assert mod.down_revision == "b0a322677f34"

    def test_migration_has_upgrade_and_downgrade(self) -> None:
        mod = _load_migration()
        assert callable(mod.upgrade)
        assert callable(mod.downgrade)
