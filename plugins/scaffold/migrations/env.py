"""Alembic environment for the plugin scaffold.

Real plugins:

1. Import their own ``register_models()`` so the plugin's tables are attached
   to a shared ``Base.metadata`` (G-02).
2. Read the database URL from ``RIGPA_DATABASE_URL`` at runtime — never hard
   code it in ``alembic.ini`` (ADR-007).
3. Do NOT import other plugins' models. ADR-007 forbids cross-plugin FKs.

The scaffold file below is deliberately minimal but syntactically valid, so
``alembic upgrade head`` / ``downgrade base`` round-trip against an empty
metadata succeeds on a fresh database.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Real plugins: replace with a `MetaData()` populated by `register_models()`.
target_metadata = None

# Runtime DSN override. The empty default lets `alembic --sql` offline mode
# still parse the config without a live DB.
_runtime_url = os.environ.get("RIGPA_DATABASE_URL", "")
if _runtime_url:
    config.set_main_option("sqlalchemy.url", _runtime_url)


# Namespaced version table so a forked plugin's migration chain doesn't collide
# with the backend kernel chain (default ``alembic_version``) or other plugins
# when they run against the same database — mirrors the Knowsys env.py pattern.
# Real plugins: rename this to ``alembic_version_<plugin>``.
_VERSION_TABLE = "alembic_version_scaffold"


def run_migrations_offline() -> None:
    """Emit SQL to stdout without a live DB connection."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table=_VERSION_TABLE,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live database."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table=_VERSION_TABLE,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
