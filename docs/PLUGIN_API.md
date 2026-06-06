# Rigpa Plugin API

This document describes the plugin contract for authors building Rigpa-v3 plugins.

---

## Overview

Rigpa plugins are standalone Python packages discovered at startup via **Python entry points**
(`importlib.metadata`). Each plugin:

1. Declares an entry point in `rigpa.plugins` group
2. Implements the `RigpaPlugin` interface
3. Registers its FastAPI router(s) into the main app
4. Optionally contributes a health check

Plugins live in `plugins/<name>/` and are installed editably alongside the core package.

---

## The `RigpaPlugin` Interface

```python
# rigpa/core/plugins.py (ABC definition)
from abc import ABC, abstractmethod
from fastapi import FastAPI

class RigpaPlugin(ABC):
    """Abstract base for all Rigpa plugins."""

    name: str  # Unique snake_case identifier
    version: str  # Semver string

    @abstractmethod
    def register(self, app: FastAPI) -> None:
        """Mount routers, middleware, or startup hooks onto *app*."""
        ...

    async def health(self) -> dict[str, str]:
        """Optional health contribution. Return {"plugin": name, "status": "ok"}."""
        return {"plugin": self.name, "status": "ok"}
```

---

## Declaring the Entry Point

In your plugin’s `pyproject.toml`:

```toml
[project.entry-points."rigpa.plugins"]
my_plugin = "rigpa_myplugin:plugin"
```

The value `rigpa_myplugin:plugin` points to the `plugin` attribute of `rigpa_myplugin/__init__.py`,
which must be an **instance** (not class) of `RigpaPlugin`:

```python
# rigpa_myplugin/__init__.py
from rigpa_myplugin.plugin import MyPlugin as plugin  # instance exposed as 'plugin'
```

---

## Plugin Settings from `.env`

Read plugin-specific settings via `pydantic-settings`. Prefix with your plugin name:

```python
# rigpa_myplugin/config.py
from pydantic_settings import BaseSettings

class MyPluginSettings(BaseSettings):
    my_plugin_api_key: str = ""
    my_plugin_timeout: float = 30.0

    model_config = {"env_file": ".env", "extra": "ignore"}

settings = MyPluginSettings()
```

In `.env`:
```
MY_PLUGIN_API_KEY=secret
MY_PLUGIN_TIMEOUT=15
```

---

## Contributing to `/health`

The core health endpoint (`GET /health`) aggregates plugin health automatically.
Your plugin’s `health()` method is called and merged into the response:

```python
async def health(self) -> dict[str, str]:
    # Perform a lightweight liveness check
    ok = await self._ping_device()
    return {"plugin": self.name, "status": "ok" if ok else "degraded"}
```

Return `{"status": "ok"}` for healthy, `{"status": "degraded"}` for partial failures,
or `{"status": "error"}` for complete failures. The main health endpoint returns HTTP 200
unless a core service is down (plugin degradation is reported but does not fail the endpoint).

---

## Minimal Example Plugin

### Directory Structure

```
plugins/hello/
├── pyproject.toml
└── src/
    └── rigpa_hello/
        ├── __init__.py
        ├── plugin.py
        └── router.py
```

### `pyproject.toml`

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "rigpa-hello"
version = "0.1.0"
description = "A minimal Rigpa plugin example"
requires-python = ">=3.12"
dependencies = ["fastapi>=0.110", "pydantic>=2.6"]

[project.entry-points."rigpa.plugins"]
hello = "rigpa_hello:plugin"

[tool.hatch.build.targets.wheel]
packages = ["src/rigpa_hello"]
```

### `src/rigpa_hello/__init__.py`

```python
from rigpa_hello.plugin import HelloPlugin as plugin  # noqa: F401
```

### `src/rigpa_hello/plugin.py`

```python
from fastapi import FastAPI

class HelloPlugin:
    name = "hello"
    version = "0.1.0"

    def register(self, app: FastAPI) -> None:
        from rigpa_hello.router import router
        app.include_router(router)

    async def health(self) -> dict[str, str]:
        return {"plugin": self.name, "status": "ok"}
```

### `src/rigpa_hello/router.py`

```python
from fastapi import APIRouter

router = APIRouter(prefix="/hello", tags=["hello"])

@router.get("/")
async def hello() -> dict[str, str]:
    return {"message": "Hello from Rigpa plugin!"}
```

### Install in dev mode

```bash
uv pip install -e plugins/hello
```

---

## Plugin Discovery Flow

At startup, `rigpa.core.plugins` runs:

```python
from importlib.metadata import entry_points

for ep in entry_points(group="rigpa.plugins"):
    plugin_instance = ep.load()
    plugin_instance.register(app)
```

No glob imports, no auto-discovery magic — only packages that declare the entry point are loaded.

---

## Rules & Constraints

- Plugin names must be unique snake_case strings
- Plugins **must not** import from `rigpa.domains.*` directly — use `rigpa.core.*` only
- All plugin routes must be under the plugin’s own prefix (e.g. `/neurolink/`, `/hello/`)
- Plugin settings come from `.env` via pydantic-settings (never hardcoded)
- Tests use `MockAdapter` only — never real hardware or network calls
- All async functions must use `async/await` (no sync blocking in async context)
