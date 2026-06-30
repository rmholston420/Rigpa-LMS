"""
Alembic environment — async SQLAlchemy migrations.
"""
from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from rigpa_lms.core.config import settings
from rigpa_lms.db.base import Base

# ── Import ALL domain models so autogenerate can detect every table ──────────
from rigpa_lms.domains.auth.models import User  # noqa: F401
from rigpa_lms.domains.practice.models import PracticeSession, PracticeArc  # noqa: F401
from rigpa_lms.domains.goals.models import Goal, GoalStep  # noqa: F401
from rigpa_lms.domains.agents.models import AgentDefinition, AgentRun  # noqa: F401
from rigpa_lms.domains.magi.models import Deliberation  # noqa: F401
from rigpa_lms.domains.governance.models import ConstitutionRule, AuditEntry  # noqa: F401
from rigpa_lms.domains.gutoe.models import GutoeHypothesis, GuoteSynthesisJob  # noqa: F401
from rigpa_lms.domains.admin.models import AuditLog  # noqa: F401
from rigpa_lms.domains.lms.models import (  # noqa: F401
    BiofeedbackGate,
    CurriculumLevel,
    PracticeSession as LMSPracticeSession,
)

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
