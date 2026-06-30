import asyncio
import os
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# Load all models so their metadata is registered
from rigpa_lms.core.database import Base  # noqa: F401
import rigpa_lms.domains.auth.models  # noqa: F401
import rigpa_lms.domains.practice.models  # noqa: F401
import rigpa_lms.domains.goals.models  # noqa: F401
import rigpa_lms.domains.goals.models_vsm  # noqa: F401
import rigpa_lms.domains.agents.models  # noqa: F401
import rigpa_lms.domains.magi.models  # noqa: F401
import rigpa_lms.domains.gutoe.models  # noqa: F401
import rigpa_lms.domains.governance.models  # noqa: F401
import rigpa_lms.domains.admin.models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    """Read DATABASE_URL from environment, converting asyncpg dialect to psycopg2 for Alembic sync."""
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError(
            "DATABASE_URL environment variable is not set. "
            "Ensure .env is loaded before running alembic."
        )
    # Alembic's synchronous runner needs postgresql:// not postgresql+asyncpg://
    return url.replace("postgresql+asyncpg://", "postgresql://").replace("?ssl=disable", "")


def run_migrations_offline() -> None:
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    url = get_url()
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = url
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
