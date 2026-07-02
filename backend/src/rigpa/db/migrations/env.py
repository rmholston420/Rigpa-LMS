"""
Alembic environment — async SQLAlchemy migrations.
"""
from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from rigpa.core.config import settings
from rigpa.db.base import Base
from rigpa.db.registry import register_models

# ── Import ALL domain models so autogenerate can detect every table ──────────
# Group C (Slice 1.C1) introduced ``register_models()`` as the single source of
# truth for ``Base.metadata``. We call it here so autogenerate sees every
# kernel + domain table without each migration env having to maintain its own
# parallel import list. The explicit imports below remain for IDE-friendly
# discoverability and to keep diff-noise low if ``register_models()`` is ever
# refactored.
register_models()

from rigpa.core.events import models as _kernel_events_models  # noqa: E402,F401
from rigpa.core import secrets_meta_model as _kernel_secrets_meta_model  # noqa: E402,F401
from rigpa.domains.apex import models as _apex_models  # noqa: E402,F401
from rigpa.domains.auth.models import User  # noqa: E402,F401
from rigpa.domains.practice.models import PracticeSession, PracticeArc  # noqa: E402,F401
from rigpa.domains.goals.models import Goal, GoalStep  # noqa: E402,F401
from rigpa.domains.agents.models import AgentDefinition, AgentRun  # noqa: E402,F401
from rigpa.domains.magi.models import Deliberation  # noqa: E402,F401
from rigpa_magi.models import (  # noqa: E402,F401
    MagiThread,
    MagiMessage,
    MagiCouncil,
    MagiCouncillorReply,
    MagiPolicyCache,
)
from rigpa.domains.governance.models import ConstitutionRule, AuditEntry  # noqa: E402,F401
from rigpa.domains.gutoe.models import GutoeHypothesis, GuoteSynthesisJob, Axiom  # noqa: E402,F401
from rigpa.domains.admin.models import AuditLog  # noqa: E402,F401

# ── Alembic config ────────────────────────────────────────────────────────────────
config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:  # type: ignore[type-arg]
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    import asyncio
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
