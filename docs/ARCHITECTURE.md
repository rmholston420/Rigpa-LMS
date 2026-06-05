# Rigpa v3 — Architecture Overview

> This document is the authoritative guide to the monorepo structure.
> Read this before reading any code.

---

## The 8 Build Layers

| Layer | Name | Key Deliverables |
|-------|------|------------------|
| 1 | Repository Scaffold & Tooling | Directory tree, pyproject.toml, Makefile, .env.template, .gitignore |
| 2 | Core Infrastructure | Settings, DB engine, Redis, security, plugins, events, resilience, LLM client |
| 3 | Auth Domain | User model, JWT endpoints, test fixtures (SQLite in-memory) |
| 4 | Practice Domain | PracticeSession FSM, EEG gate stub, session endpoints |
| 5 | Goals Domain | GoalExecution engine, step FSM, planner, WebSocket progress |
| 6 | Memory & Gnosis | Qdrant vector store, Neo4j graph, SearXNG research pipeline |
| 7 | Neurolink Plugin | EEG hardware adapters, MockAdapter, MCP server, LSL bridge |
| 8 | Infra & Quadlet | Podman Quadlet units, postgres-init, compose.dev.yml, CI workflow |

---

## Repository Layout

```
rigpa-v3/
├── backend/                    # FastAPI application (the rigpa package)
│   ├── src/
│   │   └── rigpa/
│   │       ├── core/           # Shared kernel — imported by all domains
│   │       │   ├── auth/       # JWT/password helpers re-exported
│   │       │   ├── resilience/ # Circuit breaker, retry, rate limiter, bulkhead, DLQ
│   │       │   └── events/     # Async in-process event bus + type constants
│   │       ├── domains/        # One directory per bounded context
│   │       │   ├── auth/       # User model, register/login/me endpoints
│   │       │   ├── practice/   # Practice sessions, arcs, EEG gate
│   │       │   ├── goals/      # Goal execution engine, step FSM
│   │       │   ├── memory/     # Qdrant vector store, episodic memory
│   │       │   ├── gnosis/     # SearXNG research pipeline, knowledge graph
│   │       │   ├── governance/ # Ethics layer, MAGI deliberation
│   │       │   ├── agents/     # Agent orchestration, tool registry
│   │       │   ├── magi/       # Three-pillar deliberation system
│   │       │   ├── gutoe/      # Guide of the Open Eye subsystem
│   │       │   ├── integrations/ # Third-party service adapters
│   │       │   ├── dashboard/  # Real-time WebSocket dashboard
│   │       │   └── admin/      # Superuser administration endpoints
│   │       ├── plugins/        # Plugin registry (entry points)
│   │       ├── api/
│   │       │   └── v1/         # Versioned API router
│   │       └── db/
│   │           └── migrations/ # Alembic async migrations
│   ├── tests/                  # Integration tests (SQLite in-memory)
│   ├── pyproject.toml
│   └── alembic.ini
├── frontend/                   # SvelteKit (Layer 8)
├── plugins/
│   └── neurolink/              # Optional EEG plugin package
│       └── src/
│           └── rigpa_neurolink/
│               ├── hardware/
│               │   ├── muse_s/
│               │   └── muse_athena/
│               └── mcp_server/
├── mcp_servers/
│   └── eeg_mcp/                # MCP server for EEG data
├── workers/                    # Background task workers
├── infra/
│   ├── quadlet/                # Podman Quadlet systemd unit files
│   ├── searxng/                # SearXNG configuration
│   └── postgres-init/          # PostgreSQL initialisation scripts
├── scripts/                    # Developer automation scripts
├── docs/                       # Architecture and API documentation
└── .github/
    └── workflows/              # CI/CD pipelines
```

---

## Architectural Principles

### 1. Vertical Slices
Every domain owns its complete stack: `models.py` → `repository.py` → `service.py` → `router.py` → `tests/`. No domain imports from another domain's internals. Cross-domain communication goes through the event bus.

### 2. Core as Shared Kernel
`rigpa.core` is the only shared library. It provides: settings singleton, database engine, Redis client, security utilities, resilience decorators, event bus, LLM client, and the plugin protocol. Domains import from `rigpa.core.*` only.

### 3. Plugin Isolation
The Neurolink EEG plugin is a separate Python package (`rigpa-neurolink`) installed via `uv pip install -e`. It registers itself via the `rigpa.plugins` entry point group. The core application never imports from `rigpa_neurolink` directly — it only calls the `RigpaPlugin` protocol methods.

### 4. Settings Singleton
All configuration comes from `rigpa.core.config.settings`. Never read `os.environ` directly in domain or API code. The settings object is an `lru_cache`-backed Pydantic-settings instance loaded once at process start.

### 5. Test Database Isolation
Tests use `sqlite+aiosqlite:///:memory:`. Each test function runs inside a transaction that is rolled back after the test. PostgreSQL is never required to run the test suite.

### 6. Podman-Only Runtime
All container operations use `podman` and `podman-compose`. There is no Docker dependency anywhere in the project. Production services run as rootless Podman containers managed by systemd Quadlet units.

---

## Goal Execution Data Flow

```
POST /api/v1/goals/{id}/execute
        │
        ▼
  GoalRouter (auth guard)
        │
        ▼
  GoalService.execute()
        │
        ├─► GoalRepository (load goal + steps)
        │
        ▼
  GoalExecutor.run()
        │
        ├─► StepFSM (PENDING → RUNNING → DONE|FAILED)
        │
        ├─► AgentAdapter (LLM tool calls via Ollama)
        │
        └─► EventBus.publish(GOAL_STEP_COMPLETED)
                  │
                  ▼
          WebSocket broadcast → Dashboard
```

---

## EEG Gate Check Data Flow

```
EEGPump (LSL inlet, 256 Hz)
        │
        ▼
  HardwareAdapter (MuseS | MuseAthena | MockAdapter)
        │
        ▼
  EEGHub.process_sample()
        │
        ├─► BandpowerExtractor (delta/theta/alpha/beta/gamma)
        │
        └─► FocusClassifier → EEG_STATE_CHANGED event
                  │
                  ▼
          GoalExecutor (gate check before each step)
```

---

## Security Model

- **JWT**: HS256 by default. Migrate to RS256 for multi-service deployments by swapping `JWT_ALGORITHM` in `.env`.
- **Port binding**: All services bind to `127.0.0.1` only. Reverse proxy (Caddy/nginx) terminates TLS.
- **CORS**: Configurable via `RIGPA_CORS_ORIGINS`. Never `*` in production.
- **Secrets**: All secrets in `.env` (gitignored). `.env.template` is the only committed env file.

---

## Adding a New Domain

1. Create `backend/src/rigpa/domains/{name}/` with `__init__.py`
2. Create `models.py`, `repository.py`, `service.py`, `router.py`, `schemas.py`
3. Create `tests/__init__.py` and `tests/test_{name}.py`
4. Register domain models in `rigpa/db/migrations/env.py`
5. Mount the router in `rigpa/api/v1/router.py`
6. Add event type constants to `rigpa/core/events/types.py`

## Adding a New Plugin

1. Create a new package under `plugins/` with its own `pyproject.toml`
2. Implement the `RigpaPlugin` protocol (`name`, `startup`, `shutdown`, `health_check`)
3. Register the entry point: `[project.entry-points."rigpa.plugins"] name = "package:ClassName"`

See `docs/PLUGIN_API.md` for the full plugin development guide.
