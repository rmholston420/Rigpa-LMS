"""Alembic environment for the Knowsys plugin.

Slice 2.3 wiring:

1. Import ``rigpa_knowsys.db.register_models`` so all Knowsys tables attach
   to the shared ``rigpa.db.base.Base.metadata`` (G-02 central registry).
2. Set ``target_metadata = Base.metadata`` so ``alembic revision --autogenerate``
   diffs against the full Knowsys schema on the next slice.
3. Database URL comes from ``RIGPA_DATABASE_URL`` at runtime — never
   hard-coded in ``alembic.ini`` (ADR-007).
4. This env.py does NOT import other plugins' models. ADR-007 forbids
   cross-plugin FKs, so the target metadata is intentionally scoped to
   Knowsys via the shared Base populated by ``register_models()``.
5. Knowsys owns its own Alembic version table — ``alembic_version_knowsys`` —
   so the plugin migration chain does not collide with the backend kernel
   chain (which uses the default ``alembic_version`` table) when both run
   against the same database. Without this, the second migration to run
   would either observe the wrong head or overwrite the other chain's
   bookkeeping row.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from rigpa.db.base import Base
from rigpa_knowsys.db import register_models
from sqlalchemy import engine_from_config, pool

# Populate Base.metadata with the 10 Knowsys ORM classes before Alembic
# introspects target_metadata. Safe to call multiple times (idempotent
# thanks to SQLAlchemy's declarative registry).
register_models()

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Alembic diffs against this metadata during --autogenerate. All Knowsys
# tables live on the shared Base per G-02.
target_metadata = Base.metadata

# Runtime DSN override. The empty default lets `alembic --sql` offline mode
# still parse the config without a live DB.
_runtime_url = os.environ.get("RIGPA_DATABASE_URL", "")
if _runtime_url:
    config.set_main_option("sqlalchemy.url", _runtime_url)


# Namespaced version table so the Knowsys migration chain doesn't collide
# with the backend kernel chain when both run against the same database.
_VERSION_TABLE = "alembic_version_knowsys"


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
