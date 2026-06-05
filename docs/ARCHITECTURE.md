# Rigpa v3 — Architecture Overview

> This document is the first thing a new contributor reads.
> It explains **what** the system is, **how** it is structured, and **why** each layer exists.

---

## 8-Layer Build Plan

| Layer | Name | Key Deliverables |
|-------|------|------------------|
| 1 | Repository Scaffold & Tooling | Monorepo tree, `.gitignore`, `pyproject.toml` (root + backend), `Makefile`, `.env.template`, `__init__.py` files |
| 2 | Core Infrastructure | `config`, `logging`, `database`, `redis`, `security`, `plugins`, `health`, `llm`, `resilience/*`, `events/*`, `main.py` |
| 3 | Auth Domain | `User` model, password hashing, JWT endpoints (`/token`, `/me`), SQLite test fixtures |
| 4 | Practice Domain | `PracticeSession`, `PracticeArc` models, session lifecycle, EEG gate stubs |
| 5 | Goals Domain | `Goal`, `GoalStep` models, executor, planner, WebSocket stream |
| 6 | Memory & Gnosis | Qdrant vector store, Neo4j knowledge graph, SearXNG research pipeline |
| 7 | Agents, MAGI, Governance | Tool-calling agent loop, MAGI 3-deliberation consensus, audit log |
| 8 | Neurolink Plugin | EEG hardware adapters (Muse S / Muse Athena), MockAdapter, LSL stream, MCP server |

---

## Directory Structure

```
rigpa-v3/
├── backend/                        # Python FastAPI application
│   └── src/
│       └── rigpa/                  # Top-level Python package
│           ├── core/               # Shared kernel — no domain logic
│           │   ├── auth/           # JWT / password helpers (re-exports)
│           │   ├── resilience/     # Circuit breaker, retry, rate limiter, bulkhead, DLQ
│           │   └── events/         # In-process async event bus + type constants
│           ├── domains/            # Domain-sliced vertical slices
│           │   ├── auth/           # User registration, login, JWT
│           │   ├── practice/       # Meditation session lifecycle
│           │   ├── goals/          # Goal execution engine
│           │   ├── memory/         # Vector + graph memory
│           │   ├── gnosis/         # Research / knowledge synthesis
│           │   ├── governance/     # Audit, consent, policy enforcement
│           │   ├── agents/         # Tool-calling agent loop
│           │   ├── magi/           # 3-deliberation consensus engine
│           │   ├── gutoe/          # Guided Tour of Existence module
│           │   ├── integrations/   # Third-party API connectors
│           │   ├── dashboard/      # Aggregated metrics / WebSocket feeds
│           │   └── admin/          # Superuser management endpoints
│           ├── plugins/            # Plugin loader (entry points)
│           ├── api/
│           │   └── v1/             # Versioned REST router
│           └── db/
│               └── migrations/     # Alembic async migrations
│                   └── versions/
├── frontend/                       # SvelteKit or React (future)
├── plugins/
│   └── neurolink/                  # Optional EEG hardware plugin
│       └── src/rigpa_neurolink/
│           ├── hardware/
│           │   ├── muse_s/         # Muse S BLE adapter
│           │   └── muse_athena/    # Muse Athena adapter
│           └── mcp_server/         # MCP tool server for EEG tools
├── mcp_servers/
│   └── eeg_mcp/                    # Standalone MCP server process
├── workers/                        # Background Celery / ARQ workers
├── infra/
│   ├── quadlet/                    # Podman Quadlet systemd unit files
│   ├── searxng/                    # SearXNG config
│   └── postgres-init/              # PostgreSQL init SQL
├── scripts/                        # install.sh, configure.sh, seed.sh
├── docs/                           # Architecture, ADRs, API reference
└── .github/
    └── workflows/                  # CI/CD GitHub Actions
```

---

## Architectural Principles

1. **Vertical domain slices.** Each domain (`auth`, `practice`, `goals`, …) owns its own models, schemas, service, router, and tests. No domain imports from another domain — only from `rigpa.core.*`.

2. **Core as shared kernel.** `rigpa.core` contains only infrastructure primitives: config, logging, database, redis, security, event bus, resilience, and LLM client. It has zero domain logic.

3. **Plugin isolation.** The Neurolink EEG plugin is a separate Python package installed as an entry point. The main application never imports from `rigpa_neurolink` directly — it discovers and loads plugins at runtime via `importlib.metadata`.

4. **Settings singleton.** All configuration comes from `rigpa.core.config.settings`. No domain or API module reads `os.environ` directly.

5. **Test database isolation.** Tests use `sqlite+aiosqlite:///:memory:` via the `override_db_url()` context manager. PostgreSQL is never contacted during `pytest` runs. Hardware adapters are replaced by `MockAdapter` — real hardware is never contacted in tests.

6. **Podman-only runtime.** No Docker. Container orchestration uses Podman rootless + Quadlet systemd units. `systemctl --user start rigpa.target` is the production start command.

---

## Goal Execution Data Flow

```
POST /api/v1/goals/{id}/execute
        │
        ▼
  GoalRouter (FastAPI)
        │  depends_on: get_current_user_id, get_db
        ▼
  GoalService.execute(goal_id, user_id)
        │  loads goal + steps from DB
        ▼
  GoalExecutor.run(goal)
        │  dispatches each step to the correct adapter
        ├─► LLMAdapter      (Ollama via resilient())
        ├─► SearchAdapter   (SearXNG MCP)
        ├─► MemoryAdapter   (Qdrant + Neo4j)
        └─► AgentAdapter    (tool-calling loop)
        │
        ▼
  EventBus.publish(GOAL_STEP_COMPLETED, payload)
        │
        ├─► WebSocket hub  → browser real-time update
        └─► MemoryService  → store step result in vector DB
```

---

## EEG Gate Check Data Flow

```
PracticeSession.start()
        │
        ▼
  EEGGateService.check_readiness(user_id)
        │
        ▼
  PluginRegistry["neurolink"].get_hub()
        │
        ▼
  EEGHub.get_current_state()
        │  reads from LSL stream (or MockAdapter in tests)
        ▼
  Returns: EEGState {focus, calm, quality}
        │
        ├─ quality >= threshold → session PERMITTED
        └─ quality < threshold  → session DEFERRED + event published
```

---

## Security Model

- **JWT HS256** is the current algorithm. Migration path to RS256 is a settings-only change (`JWT_ALGORITHM=RS256`) when a key pair is provisioned.
- **Port binding**: backend binds to `127.0.0.1:8000` only. Nginx or Caddy terminates TLS and proxies.
- **CORS**: Origins are allowlisted via `RIGPA_CORS_ORIGINS`. Production must list only the frontend origin.
- **Passwords**: bcrypt via passlib. No plaintext passwords are ever logged or stored.
- **Secrets**: `.env` is gitignored. `.env.template` contains only `CHANGEME` placeholders.

---

## Adding a New Domain

1. Create `backend/src/rigpa/domains/{name}/` with `__init__.py`.
2. Add `models.py` (SQLAlchemy), `schemas.py` (Pydantic v2), `service.py`, `router.py`.
3. Create `tests/` subdirectory with `conftest.py` using SQLite in-memory fixture.
4. Register the router in `backend/src/rigpa/api/v1/router.py`.
5. Import the model in `backend/src/rigpa/db/migrations/env.py` so Alembic can autogenerate.
6. Run `make migrate` to generate and apply the migration.

---

## Adding a New Plugin

1. Create a new package under `plugins/` with its own `pyproject.toml`.
2. Implement the `RigpaPlugin` protocol (`name`, `startup`, `shutdown`, `health_check`).
3. Register the entry point in the plugin's `pyproject.toml`:
   ```toml
   [project.entry-points."rigpa.plugins"]
   myplugin = "rigpa_myplugin:MyPlugin"
   ```
4. See `docs/PLUGIN_API.md` for the full contract and test patterns.
