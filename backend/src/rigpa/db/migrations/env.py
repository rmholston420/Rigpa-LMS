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

# ── Import ALL domain models so autogenerate can detect every table ──────────
# Each import is wrapped so a bad name causes a clear error, not a silent miss.

try:
    from rigpa.domains.auth.models import User  # noqa: F401
except ImportError as _e:
    raise ImportError(f"[env.py] auth models: {_e}") from _e

try:
    from rigpa.domains.practice.models import PracticeSession, PracticeArc  # noqa: F401
except ImportError as _e:
    raise ImportError(f"[env.py] practice models: {_e}") from _e

try:
    from rigpa.domains.goals.models import Goal, GoalStep  # noqa: F401
except ImportError as _e:
    raise ImportError(f"[env.py] goals models: {_e}") from _e

try:
    from rigpa.domains.agents.models import AgentDefinition, AgentRun  # noqa: F401
except ImportError as _e:
    raise ImportError(f"[env.py] agents models: {_e}") from _e

try:
    from rigpa.domains.magi.models import Deliberation  # noqa: F401
except ImportError as _e:
    raise ImportError(f"[env.py] magi models: {_e}") from _e

try:
    from rigpa.domains.governance.models import ConstitutionRule, AuditLog  # noqa: F401
except ImportError as _e:
    raise ImportError(f"[env.py] governance models: {_e}") from _e

try:
    from rigpa.domains.gutoe.models import Hypothesis, GutoeSynthesisJob  # noqa: F401
except ImportError as _e:
    raise ImportError(f"[env.py] gutoe models: {_e}") from _e

try:
    from rigpa.domains.admin.models import AuditLog as AdminAuditLog  # noqa: F401
except ImportError as _e:
    raise ImportError(f"[env.py] admin models: {_e}") from _e

# ── Alembic config ───────────────────────────────────────────────────────────────────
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
