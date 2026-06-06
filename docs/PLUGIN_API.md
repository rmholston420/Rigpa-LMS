# Rigpa Plugin API

This document is the authoritative contract for authors building plugins for
Rigpa v3.  A plugin is a standalone Python package that integrates with the
Rigpa backend via Python entry points, the `RigpaPlugin` ABC, and the
`rigpa.plugins` entry point group.

---

## Overview

Plugins extend Rigpa without modifying the core package.  They are discovered
at runtime via `importlib.metadata` entry points — no glob imports, no
auto-discovery magic.  Each plugin:

1. Declares a `rigpa.plugins` entry point in its `pyproject.toml`.
2. Implements the `RigpaPlugin` ABC.
3. Optionally registers FastAPI routes, contributes to `/health`, and reads
   its own settings from the shared `.env`.

---

## Creating a New Plugin Package

### Directory layout

```
plugins/
└── my-plugin/
    ├── pyproject.toml
    ├── README.md
    ├── src/
    │   └── rigpa_myplugin/
    │       ├── __init__.py
    │       ├── plugin.py        ← RigpaPlugin implementation
    │       ├── router.py        ← FastAPI routes (optional)
    │       ├── schemas.py
    │       ├── service.py
    │       └── settings.py      ← plugin-specific settings
    └── tests/
        └── test_plugin.py
```

### `pyproject.toml` skeleton

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "rigpa-myplugin"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "rigpa",          # core package
    "fastapi",
    "pydantic-settings",
]

# ── Entry point declaration ──────────────────────────────────────────────────
[project.entry-points."rigpa.plugins"]
myplugin = "rigpa_myplugin.plugin:MyPlugin"
```

The key name (`myplugin`) becomes the plugin's identity string in logs and
the health endpoint.  The value is the dotted import path to the class.

---

## The `RigpaPlugin` ABC

```python
# rigpa.core.plugins — excerpt showing the full interface

from abc import ABC, abstractmethod
from fastapi import FastAPI


class RigpaPlugin(ABC):
    """Abstract base class every Rigpa plugin must implement."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique machine-readable name, e.g. 'neurolink'."""

    @property
    @abstractmethod
    def version(self) -> str:
        """SemVer string, e.g. '1.0.0'."""

    async def setup(self, app: FastAPI) -> None:
        """Called once at application startup.

        Register routes, open connections, start background tasks here.
        Must be idempotent — may be called again after teardown in tests.
        """

    async def teardown(self) -> None:
        """Called at application shutdown.

        Close connections, cancel background tasks here.
        """

    async def health(self) -> dict:
        """Return a health status dict contributed to GET /health.

        Must return at minimum {"status": "ok"} or {"status": "degraded"}.
        Never raise — return {"status": "error", "detail": str(exc)} instead.
        """
        return {"status": "ok"}
```

---

## Implementing `RigpaPlugin`

```python
# plugins/my-plugin/src/rigpa_myplugin/plugin.py

from __future__ import annotations

from fastapi import FastAPI

from rigpa.core.plugins import RigpaPlugin
from rigpa_myplugin.router import router as myplugin_router
from rigpa_myplugin.settings import MyPluginSettings


class MyPlugin(RigpaPlugin):
    """Minimal example plugin."""

    _settings: MyPluginSettings

    @property
    def name(self) -> str:
        return "myplugin"

    @property
    def version(self) -> str:
        return "0.1.0"

    async def setup(self, app: FastAPI) -> None:
        self._settings = MyPluginSettings()

        if not self._settings.enabled:
            return  # feature-flagged off — do nothing

        app.include_router(
            myplugin_router,
            prefix="/api/v1/myplugin",
            tags=["myplugin"],
        )

    async def teardown(self) -> None:
        pass

    async def health(self) -> dict:
        try:
            return {"status": "ok", "version": self.version}
        except Exception as exc:
            return {"status": "error", "detail": str(exc)}
```

---

## Reading Plugin Settings from `.env`

Each plugin defines its own `Settings` subclass.  All env variable names
**must** be namespaced with `RIGPA_PLUGIN_<PLUGINNAME>_` to avoid collisions.

```python
# plugins/my-plugin/src/rigpa_myplugin/settings.py

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class MyPluginSettings(BaseSettings):
    """Settings for the myplugin plugin.

    All variables are read from the shared .env file (or environment).
    Namespace: RIGPA_PLUGIN_MYPLUGIN_*
    """

    model_config = SettingsConfigDict(
        env_prefix="RIGPA_PLUGIN_MYPLUGIN_",
        extra="ignore",
        case_sensitive=False,
    )

    enabled: bool = False
    api_key: str = ""
    timeout_seconds: int = 30
```

In `.env`:

```env
RIGPA_PLUGIN_MYPLUGIN_ENABLED=true
RIGPA_PLUGIN_MYPLUGIN_API_KEY=sk-...
RIGPA_PLUGIN_MYPLUGIN_TIMEOUT_SECONDS=60
```

> **Never** read `os.environ` directly in plugin code.  Always use the
> `Settings` class so values are typed, validated, and testable.

---

## Declaring the `rigpa.plugins` Entry Point

The entry point group is `rigpa.plugins`.  The key is your plugin's `name`
string.  The value is the fully-qualified class path.

```toml
# In plugins/my-plugin/pyproject.toml

[project.entry-points."rigpa.plugins"]
myplugin = "rigpa_myplugin.plugin:MyPlugin"
```

After `uv pip install -e plugins/my-plugin`, the plugin is discoverable:

```bash
python -c "
from importlib.metadata import entry_points
eps = entry_points(group='rigpa.plugins')
for ep in eps:
    print(ep.name, ep.value)
"
# myplugin  rigpa_myplugin.plugin:MyPlugin
```

---

## Contributing to `/health`

The health endpoint aggregates `plugin.health()` from every loaded plugin.
Your implementation must:

- Return `{"status": "ok"}` when healthy.
- Return `{"status": "degraded", "detail": "..."}` for partial failures.
- Return `{"status": "error", "detail": "..."}` for hard failures.
- **Never raise** — exceptions propagate as `"error"` status, not HTTP 500.
- Complete within **500 ms** — health probes are on the hot path.

```python
async def health(self) -> dict:
    try:
        latency_ms = await self._probe_subsystem()
        return {"status": "ok", "latency_ms": latency_ms}
    except TimeoutError:
        return {"status": "degraded", "detail": "subsystem slow"}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}
```

---

## Testing Your Plugin

All tests must use `MockAdapter` — never real hardware or network:

```python
# plugins/my-plugin/tests/test_plugin.py

import pytest
from httpx import ASGITransport, AsyncClient
from fastapi import FastAPI

from rigpa_myplugin.plugin import MyPlugin


@pytest.fixture
async def app_with_plugin(monkeypatch):
    monkeypatch.setenv("RIGPA_PLUGIN_MYPLUGIN_ENABLED", "true")
    monkeypatch.setenv("RIGPA_PLUGIN_MYPLUGIN_API_KEY", "test-key")

    app = FastAPI()
    plugin = MyPlugin()
    await plugin.setup(app)
    yield app
    await plugin.teardown()


@pytest.mark.asyncio
async def test_health_ok(app_with_plugin):
    plugin = MyPlugin()
    result = await plugin.health()
    assert result["status"] == "ok"


@pytest.mark.asyncio
async def test_routes_registered(app_with_plugin):
    async with AsyncClient(
        transport=ASGITransport(app=app_with_plugin), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/myplugin/status")
        assert response.status_code != 500
```

---

## Minimal Plugin — Complete Example

This is the smallest possible valid plugin:

```python
# rigpa_hello/plugin.py
from __future__ import annotations
from fastapi import FastAPI
from rigpa.core.plugins import RigpaPlugin


class HelloPlugin(RigpaPlugin):
    @property
    def name(self) -> str:
        return "hello"

    @property
    def version(self) -> str:
        return "0.1.0"

    async def setup(self, app: FastAPI) -> None:
        @app.get("/api/v1/hello", tags=["hello"])
        async def hello() -> dict:
            return {"message": "Hello from HelloPlugin"}

    async def teardown(self) -> None:
        pass

    async def health(self) -> dict:
        return {"status": "ok"}
```

```toml
# pyproject.toml
[project.entry-points."rigpa.plugins"]
hello = "rigpa_hello.plugin:HelloPlugin"
```

---

## Plugin Checklist

Before submitting a plugin:

- [ ] `RigpaPlugin` ABC fully implemented (`name`, `version`, `setup`, `teardown`, `health`)
- [ ] Entry point declared in `pyproject.toml` under `[project.entry-points."rigpa.plugins"]`
- [ ] Settings namespaced `RIGPA_PLUGIN_<NAME>_*`
- [ ] Settings read via `pydantic-settings`, never `os.environ`
- [ ] All async code uses `async/await` — no `time.sleep`, no sync blocking
- [ ] Tests use `MockAdapter` only — no real hardware
- [ ] `health()` never raises — returns error dict instead
- [ ] Plugin is feature-flagged via `enabled: bool = False` setting
- [ ] Routes registered under `/api/v1/<pluginname>/`
- [ ] `uv run make test` passes at ≥80% coverage
- [ ] `uv run make lint` — zero ruff/mypy errors
