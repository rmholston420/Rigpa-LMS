"""Alembic environment for the Knowsys plugin.

Slice 2.1 keeps this file scaffold-parity (no models registered yet):

1. Slice 2.3 will import ``rigpa_knowsys.db.register_models`` here so all
   Knowsys tables attach to a shared ``Base.metadata`` (G-02).
2. The database URL is read from ``RIGPA_DATABASE_URL`` at runtime — never
   hard-coded in ``alembic.ini`` (ADR-007).
3. This env.py does NOT import other plugins' models. ADR-007 forbids
   cross-plugin FKs.

The file below is deliberately minimal but syntactically valid, so
``alembic upgrade head`` / ``downgrade base`` round-trip against an empty
metadata succeeds on a fresh database until Slice 2.3 lands.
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


def run_migrations_offline() -> None:
    """Emit SQL to stdout without a live DB connection."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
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
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
