"""
Alembic environment — async SQLAlchemy migrations.

This file is executed by Alembic for both ``offline`` (SQL script generation)
and ``online`` (live database) migration modes.

Configuration:
    - Database URL comes from ``rigpa.core.config.settings.database_url``
    - ``target_metadata`` is set to ``Base.metadata`` so autogenerate works
    - All domain models must be imported below so Alembic can see their tables
"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from rigpa.core.config import settings
from rigpa.db.base import Base

# ── Import all domain models so Alembic autogenerate can detect them ─────────
# Add one import per domain model file as layers are built, e.g.:
# from rigpa.domains.auth.models import UserModel
# from rigpa.domains.practice.models import SessionModel
# (Leave empty stubs here until Layer 4 adds real models)

# ── Alembic config object ─────────────────────────────────────────────────────
config = context.config

# Override sqlalchemy.url with the value from pydantic-settings
config.set_main_option("sqlalchemy.url", settings.database_url)

# Set up Python logging from alembic.ini if present
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Metadata for autogenerate
target_metadata = Base.metadata


# ── Offline mode (generates SQL script without connecting) ────────────────────

def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.

    This configures the context with just a URL and not an Engine;
    calls to context.execute() emit the given string to the script output.
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


# ── Online mode (connects to the database and applies migrations) ─────────────

def do_run_migrations(connection) -> None:  # type: ignore[type-arg]
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create an async engine and run migrations inside a connection."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in online mode using asyncio."""
    import asyncio
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
