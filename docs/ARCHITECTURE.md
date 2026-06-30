# Rigpa-v3 Architecture

## Overview

Rigpa-v3 is a FastAPI-based monorepo implementing a contemplative AI assistant platform. It uses a **domain-sliced vertical architecture** across **8 build layers**, where each domain owns its full stack from the API route down to the database model.

## Stack

| Component | Technology |
|-----------|------------|
| Runtime | Python 3.12 |
| API framework | FastAPI (async) |
| ORM | SQLAlchemy 2 async |
| Settings | pydantic-settings |
| Package manager | uv |
| Container runtime | Podman rootless (no Docker) |
| Test DB | SQLite in-memory (aiosqlite) |
| Production DB | PostgreSQL via asyncpg |
| Plugin system | Python entry points (importlib.metadata) |

## 8-Layer Build Sequence

| Layer | What it delivers |
|-------|------------------|
| **1 — Scaffold & Tooling** | Monorepo directory tree, `.gitignore`, `pyproject.toml` files, `Makefile`, `.env.template`, empty `__init__.py` stubs |
| **2 — Core Primitives** | `rigpa_lms.core.config` (pydantic-settings), `rigpa_lms.core.db` (async engine factory), `rigpa_lms.core.security` (JWT/passlib), `rigpa_lms.core.logging` (structlog) |
| **3 — Base Models & Repository** | SQLAlchemy `Base`, `TimestampMixin`, generic async `Repository[T]`, common Pydantic schemas |
| **4 — Auth Domain** | User model, hashed-password auth, JWT issue/refresh, role enum, full test coverage |
| **5 — Practice & Goals Domains** | Sessions, entries, goal tracking, streak logic — the core contemplative data model |
| **6 — Memory, Gnosis & Agents Domains** | Vector memory (Qdrant), knowledge graph (Neo4j), agent orchestration, resilience wrappers (tenacity) |
| **7 — Plugin & Neurolink Integration** | Entry-point plugin loader, `rigpa_neurolink` Muse S/Athena hardware abstraction, MockAdapter for test isolation, LSL bridge, EEG MCP server |
| **8 — API, Infra & CI** | FastAPI app factory, all domain routers mounted at `/api/v1/`, Podman Quadlet units, GitHub Actions CI |

## Domain-Sliced Layout

Every domain under `backend/src/rigpa_lms/domains/{name}/` owns:

```
{domain}/
├── __init__.py
├── models.py       # SQLAlchemy ORM models
├── schemas.py      # Pydantic request/response schemas
├── repository.py   # Async repository (extends core BaseRepository)
├── service.py      # Business logic, no direct DB access
├── router.py       # FastAPI APIRouter, mounted by the app factory
└── tests/
    ├── __init__.py
    ├── test_models.py
    ├── test_service.py
    └── test_router.py
```

No domain imports from another domain's internals. Cross-domain communication goes through service interfaces or events (`rigpa_lms.core.events`).

## Domains

| Domain | Responsibility |
|--------|----------------|
| `auth` | User identity, JWT, roles, RBAC |
| `practice` | Meditation sessions, timer, entries |
| `goals` | Intention setting, milestone tracking, streaks |
| `memory` | Long-term semantic memory (Qdrant vectors) |
| `gnosis` | Knowledge graph of concepts and insights (Neo4j) |
| `governance` | System-wide policies, feature flags, rate limits |
| `agents` | AI agent definitions, tool registries, run history |
| `magi` | Multi-agent governance intelligence (meta-reasoning) |
| `gutoe` | Guided user tours and onboarding experience |
| `integrations` | External service webhooks (calendar, health APIs) |
| `dashboard` | Aggregated user analytics and progress views |
| `admin` | Platform administration, user management |

## Plugin System

Plugins are discovered at startup via Python entry points declared in their own `pyproject.toml`:

```toml
[project.entry-points."rigpa_lms.plugins"]
neurolink = "rigpa_neurolink:NeuroLinkPlugin"
```

The `rigpa_lms.plugins` loader calls `importlib.metadata.entry_points(group="rigpa_lms.plugins")` and initialises each plugin only when its feature flag is enabled in settings. Hardware access is always behind a `RIGPA_PLUGIN_NEUROLINK_HARDWARE=false` guard so tests never touch real devices.

## Configuration

All configuration comes from `rigpa_lms.core.config.settings` — a `pydantic-settings` `BaseSettings` instance that reads from environment variables and `.env`. No module-level `os.getenv()` calls. The `.env.template` in the repo root is the canonical reference for all environment variables.

## Conventions

- All async code uses `async/await` — no `run_until_complete`, no sync blocking in async context
- No glob imports or auto-discovery — every import is explicit
- `MockAdapter` replaces all hardware in tests; never instantiate real hardware classes in test code
- Migrations live in `backend/src/rigpa_lms/db/migrations/` (Alembic); never use `Base.metadata.create_all` in production
