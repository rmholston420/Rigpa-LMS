# Rigpa Plugin API

This document is the authoritative contract for **Rigpa plugin authors**.
A plugin is a separate Python package installed alongside the core `rigpa`
package.  Plugins extend Rigpa at runtime without modifying core source.

---

## Overview

Rigpa discovers plugins via **Python entry points** (`importlib.metadata`
group `rigpa.plugins`).  At startup `core/plugins.py` loads every entry
point in that group, instantiates each class, and calls `startup()`.  On
shutdown `shutdown()` is called in reverse registration order.

```
your-package/
├── pyproject.toml            ← declares entry point
└── src/
    └── rigpa_yourplugin/
        ├── __init__.py       ← exports YourPlugin class
        ├── plugin.py         ← implements RigpaPlugin
        ├── router.py         ← FastAPI router (optional)
        └── settings.py       ← plugin-specific settings (optional)
```

---

## The `RigpaPlugin` Protocol

Every plugin class must satisfy the `RigpaPlugin` runtime-checkable Protocol
defined in `rigpa.core.plugins`:

```python
from typing import Protocol, runtime_checkable, Any

@runtime_checkable
class RigpaPlugin(Protocol):
    """Protocol every Rigpa plugin must satisfy."""

    # Class-level string identifying this plugin.  Must be unique.
    name: str

    async def startup(self, app: Any) -> None:
        """Called once at application startup.

        Use this to:
        - Mount your FastAPI router onto the app
        - Open database / hardware connections
        - Register background tasks

        Args:
            app: The FastAPI application instance.
        """
        ...

    async def shutdown(self) -> None:
        """Called once at application shutdown.

        Use this to:
        - Close connections opened in startup()
        - Flush buffers
        - Cancel background tasks
        """
        ...

    async def health_check(self) -> bool:
        """Return True if the plugin is healthy, False otherwise.

        Called by GET /health to aggregate plugin health.
        Must complete quickly (< 500 ms) — it runs in the HTTP path.
        """
        ...
```

> The loader calls `isinstance(instance, RigpaPlugin)` at load time.
> Any class that does not satisfy all three method signatures will be
> rejected with an error log and **not** registered.

---

## Declaring the Entry Point

In your plugin package's `pyproject.toml`:

```toml
[project]
name = "rigpa-yourplugin"
version = "0.1.0"
dependencies = ["rigpa>=3.0.0"]

[project.entry-points."rigpa.plugins"]
yourplugin = "rigpa_yourplugin:YourPlugin"
#             ^^^^^^^^^^^^^^^^^^^^^^^^^
#             Python import path to the class
```

The key (`yourplugin`) is used only for entry-point lookup.  The actual
name used inside Rigpa is `YourPlugin.name`, which must be unique across
all installed plugins.

Install the plugin into the same virtual environment as rigpa:

```bash
uv add --editable ../plugins/rigpa-yourplugin   # local dev
pip install rigpa-yourplugin                    # from PyPI
```

---

## Plugin-Specific Settings

All plugin settings must live under a **namespaced prefix** in `.env`:

```env
# .env
RIGPA_PLUGIN_YOURPLUGIN_ENABLED=true
RIGPA_PLUGIN_YOURPLUGIN_DEVICE=device-id
RIGPA_PLUGIN_YOURPLUGIN_TIMEOUT=30
```

Read them by subclassing `pydantic_settings.BaseSettings` inside your
plugin.  Use the same `env_file` path as core rigpa:

```python
# rigpa_yourplugin/settings.py
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parents[4] / ".env"

class YourPluginSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_prefix="RIGPA_PLUGIN_YOURPLUGIN_",
        extra="ignore",
        case_sensitive=False,
    )

    enabled: bool = False
    device: str = "default"
    timeout: int = 30

yourplugin_settings = YourPluginSettings()
```

> **Never** read `os.environ` directly.  Always use pydantic-settings so
> that `.env` file, environment variable, and default fallback all work
> consistently.

---

## Contributing to `/health`

`GET /health` aggregates `health_check()` from every registered plugin.
Return `True` to signal the plugin is operational; `False` to signal
degradation.  The overall health status becomes `degraded` if any plugin
returns `False`, but the endpoint still returns HTTP 200 (not 500) so
uptime monitors stay green during partial outages.

```python
async def health_check(self) -> bool:
    try:
        # e.g. ping your hardware or external service
        return await self._client.ping(timeout=0.5)
    except Exception:
        return False
```

---

## Mounting a Router

Mount your FastAPI router inside `startup()`:

```python
from fastapi import FastAPI
from .router import router

async def startup(self, app: FastAPI) -> None:
    app.include_router(router, prefix="/api/v1/yourplugin", tags=["yourplugin"])
```

Use the v1 prefix convention so your endpoints appear in `/docs` under
the standard API tree.

---

## Minimal Example Plugin

A complete, working plugin that does nothing but satisfy the contract:

```python
# rigpa_example/plugin.py
from __future__ import annotations
import structlog
from typing import Any

log = structlog.get_logger(__name__)


class ExamplePlugin:
    """Minimal Rigpa plugin — illustrates the full contract."""

    name: str = "example"

    def __init__(self) -> None:
        self._healthy: bool = False

    async def startup(self, app: Any) -> None:
        log.info("example_plugin_startup")
        # Mount router, open connections, etc.
        self._healthy = True

    async def shutdown(self) -> None:
        log.info("example_plugin_shutdown")
        self._healthy = False

    async def health_check(self) -> bool:
        return self._healthy
```

```toml
# pyproject.toml
[project]
name = "rigpa-example"
version = "0.1.0"
dependencies = ["rigpa>=3.0.0"]

[project.entry-points."rigpa.plugins"]
example = "rigpa_example.plugin:ExamplePlugin"
```

---

## Database Migrations

Each plugin owns its **own** Alembic tree under
`plugins/<name>/migrations/` (its own `alembic.ini`, `env.py`, and
`versions/`). The kernel migration target (`make migrate`, which runs
`backend/alembic.ini`) creates **only kernel tables** — it does *not* touch
plugin tables. A fresh database therefore needs plugin migrations applied
separately, or plugin tables (e.g. knowsys `notes`, gnosis research tables)
never get created and ingest/research endpoints 500 with
`relation "notes" does not exist`.

> **Postgres image must provide the `pgvector` extension.** The knowsys and
> gnosis migrations run `CREATE EXTENSION IF NOT EXISTS vector;` for embedding
> columns, which plain `postgres:16-alpine` and `timescale/timescaledb:*` do
> **not** ship. Both compose files therefore use `pgvector/pgvector:pg16`
> (`compose.dev.yml` and `infra/docker-compose.common.yml`). A stock Postgres
> image fails these migrations with `extension "vector" is not available`.

### Applying migrations to a fresh database

```bash
# Kernel tables + every plugin's tables in one shot:
make migrate-all

# …or the two steps separately:
make migrate           # kernel tables (backend/alembic.ini)
make migrate-plugins   # knowsys, gnosis, magi, scaffold
```

### How the plugin runner derives its DSN

Plugin `env.py` reads the database URL from **`RIGPA_DATABASE_URL`** (not
`DATABASE_URL`) and uses a **synchronous** engine, so the async driver used at
runtime must be normalized to its sync equivalent:

| Runtime `DATABASE_URL`                        | Plugin `RIGPA_DATABASE_URL`                 |
| --------------------------------------------- | ------------------------------------------- |
| `postgresql+asyncpg://user:pw@host:5432/db`   | `postgresql+psycopg://user:pw@host:5432/db` |
| `sqlite+aiosqlite:///./rigpa-dev.db`          | `sqlite:///./rigpa-dev.db`                  |

`make migrate-plugins` performs this normalization automatically from
`DATABASE_URL`; set `RIGPA_DATABASE_URL` explicitly to override it. The sync
Postgres driver is `psycopg` (psycopg3), already a backend dependency.

Each plugin writes to its **own** `alembic_version_<plugin>` version table, so
the plugin chains never collide with each other or with the kernel chain
(default `alembic_version`) when they share one database.

### Immediate manual unblock (Postgres)

```bash
export RIGPA_DATABASE_URL="postgresql+psycopg://rigpa:rigpa-dev@localhost:5432/rigpa"
for p in knowsys gnosis magi scaffold; do
  uv run alembic --config "plugins/$p/migrations/alembic.ini" upgrade head
done
```

---

## Plugin Loading Lifecycle

```
Application startup
       │
       ▼
  discover_plugins()        # loads all rigpa.plugins entry points
       │
       ▼
  isinstance check          # rejects any class not satisfying RigpaPlugin
       │
       ▼
  registry.register()       # adds to PluginRegistry keyed by plugin.name
       │
       ▼
  setup_plugins()           # calls plugin.startup(app) for each plugin
       │
  ── app serves requests ──
       │
  teardown_plugins()        # calls plugin.shutdown() in reverse order
       │
       ▼
  Application shutdown
```

If `startup()` raises an exception, Rigpa logs the error and **continues
starting** — the plugin is marked unavailable rather than crashing the
process.  Design `startup()` to be idempotent and safe to call repeatedly.

---

## Checklist for New Plugin Authors

- [ ] Package name follows `rigpa-<name>` convention
- [ ] Module name follows `rigpa_<name>` convention (importable)
- [ ] `name` class attribute is unique across all plugins
- [ ] All three Protocol methods implemented with correct `async` signatures
- [ ] Entry point declared under `rigpa.plugins` group in `pyproject.toml`
- [ ] Settings use `RIGPA_PLUGIN_<NAME>_` prefix
- [ ] `health_check()` completes in < 500 ms
- [ ] `shutdown()` closes all resources opened in `startup()`
- [ ] Tests use `MockAdapter` — never real hardware
- [ ] `RIGPA_PLUGIN_<NAME>_HARDWARE=false` is the default
