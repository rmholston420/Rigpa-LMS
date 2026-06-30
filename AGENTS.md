# AGENTS.md — Rigpa-LMS Standing Context

## Project
Name: rigpa-lms
Python package root: rigpa_lms/
Primary framework: FastAPI + SQLAlchemy (async) + Alembic
Frontend: React + TypeScript (Vite)
Container runtime: Podman / Docker Compose

## Monorepo Structure
rigpa-lms/
├── rigpa_lms/               # Python package (was rigpa_v3/)
│   ├── core/                # Shared: db, llm, qdrant, config, auth
│   ├── domains/
│   │   ├── tektos/          # Task/project management (Rigpa-v3 origin)
│   │   ├── gnosis/          # Knowledge vault (Gnosis-KB origin)
│   │   ├── magi/            # AI research agents (UIA origin)
│   │   ├── gutoe/           # Journal/reflection (Rigpa-v3 origin)
│   │   ├── neurolink/       # EEG pipeline (Neurolink-v1 origin)
│   │   └── lms/             # NEW: curriculum + biofeedback gating
│   └── plugins/             # Optional domain plugins
├── frontend/                # React app (unified)
├── tests/                   # All tests (≥85% coverage required)
├── alembic/                 # Single Alembic env, versioned_dir per domain
├── compose.dev.yml
└── pyproject.toml

## Conventions
- All imports: from rigpa_lms.core.xxx import yyy (never relative beyond 1 level)
- All domain routers registered in rigpa_lms/main.py under /api/v1/{domain}/
- Alembic: one revision branch per domain, named {domain}_YYYYMMDD_HHMM
- Tests: tests/{domain}/test_*.py, use pytest-asyncio, AsyncClient fixtures
- Vector DB: pgvector for structured domain data; Qdrant for magi/lms semantic search
- Coverage target: ≥85% per domain, measured with pytest-cov

## Shared Services (already wired in core/)
- core/database.py — AsyncSession factory, get_db dependency
- core/llm.py — LiteLLM wrapper, model routing
- core/qdrant.py — QdrantClient singleton, collection helpers
- core/auth.py — JWT middleware, get_current_user dependency
- core/config.py — Pydantic Settings, reads .env

## Environment Variables (in .env, never committed)
DATABASE_URL, QDRANT_URL, QDRANT_API_KEY, OPENAI_API_KEY,
ANTHROPIC_API_KEY, SECRET_KEY, MUSE_DEVICE_ID

## Git Discipline
- Branch per phase: phase/1-scaffold, phase/2-gnosis, etc.
- PR to main after each phase passes CI
- Never commit .env, never commit __pycache__
