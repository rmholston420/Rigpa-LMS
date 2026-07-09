.PHONY: install dev dev-only dev-external test test-neurolink test-phase-1 test-phase-2 knowsys-reindex lint typecheck format build up down logs migrate migrate-gen migrate-plugins migrate-all db-up db-down db-ps doctor backup restore substrate-up substrate-down substrate-ps substrate-logs substrate-wait gen-sdk frontend-install frontend-typecheck frontend-test frontend-build frontend-verify-chunk frontend-check

# RUNTIME detection: prefer podman, fall back to docker. CI sets RUNTIME=docker.
RUNTIME ?= $(shell command -v podman >/dev/null 2>&1 && echo podman || echo docker)
# COMPOSE: prefer podman-compose binary, fall back to '<runtime> compose' (built-in v2/v4+)
COMPOSE := $(shell command -v podman-compose 2>/dev/null || echo "$(RUNTIME) compose")

# Phase 1 substrate compose files. Dev uses podman-compose; CI uses docker-compose.
# Both inherit from infra/docker-compose.common.yml via `extends:`.
SUBSTRATE_COMPOSE_DEV := infra/podman-compose.yml
SUBSTRATE_COMPOSE_CI  := infra/docker-compose.yml
SUBSTRATE_COMPOSE     ?= $(if $(filter docker,$(RUNTIME)),$(SUBSTRATE_COMPOSE_CI),$(SUBSTRATE_COMPOSE_DEV))

install:
	./scripts/install.sh

# Standard dev: start Podman containers + uvicorn
# Use this when v2 is NOT running (fresh machine or after docker stop)
dev: db-up
	uv run uvicorn rigpa.main:app --reload --reload-dir backend/src --port 8000 --log-level debug

# dev-only: skip db-up entirely, just run uvicorn
# Use this when services are already running (e.g. Rigpa-v2 Docker stack on same ports)
dev-only:
	uv run uvicorn rigpa.main:app --reload --reload-dir backend/src --port 8000 --log-level debug

# dev-external: alias for dev-only (semantic clarity)
# "external" = services managed outside this repo (v2 Docker stack, system services, etc.)
dev-external: dev-only

db-up:
	@echo "[db-up] Checking if services are already bound on required ports..."
	@if ss -tlnp 2>/dev/null | grep -qE '5432|6379|6333|7474'; then \
		echo "[db-up] Ports 5432/6379/6333/7474 already in use — skipping container start."; \
		echo "[db-up] If you need Podman containers, run: make db-down-external && make db-up-force"; \
		echo "[db-up] To run the backend against existing services: make dev-only"; \
	 else \
		$(COMPOSE) -f compose.dev.yml up -d; \
		echo "Waiting for Postgres to be ready..."; \
		until podman exec rigpa-postgres-dev pg_isready -U rigpa -q 2>/dev/null; do sleep 1; done; \
		echo "Postgres is ready."; \
	fi

# Force-start Podman containers regardless of port check (use when you've freed the ports)
db-up-force:
	$(COMPOSE) -f compose.dev.yml up -d
	@echo "Waiting for Postgres to be ready..."
	@until podman exec rigpa-postgres-dev pg_isready -U rigpa -q 2>/dev/null; do sleep 1; done
	@echo "Postgres is ready."

# Stop the v2 Docker stack if you want to reclaim ports for Podman
db-down-external:
	@echo "[db-down-external] Stopping Docker-managed v2 stack..."
	@docker stop $$(docker ps -q) 2>/dev/null || echo "No Docker containers running."
	@echo "Ports freed. Run: make db-up-force"

db-down:
	$(COMPOSE) -f compose.dev.yml down

db-ps:
	$(COMPOSE) -f compose.dev.yml ps

migrate:
	uv run alembic --config backend/alembic.ini upgrade head

migrate-gen:
	uv run alembic --config backend/alembic.ini revision --autogenerate -m "$(msg)"

# Plugins that own an Alembic migration tree (each has its own alembic.ini,
# env.py, versions/, and a namespaced alembic_version_<plugin> table).
MIGRATION_PLUGINS := knowsys gnosis magi scaffold

# migrate-plugins: apply every plugin's Alembic migration chain.
#
# The `migrate` target above only creates KERNEL tables (backend/alembic.ini).
# Plugin tables (e.g. knowsys `notes`, gnosis research tables) live in separate
# per-plugin Alembic trees and are NOT created by `migrate`. Run this after
# `migrate` on a fresh database, or use `migrate-all`.
#
# Plugin env.py files read RIGPA_DATABASE_URL and use a SYNCHRONOUS engine, so
# the async driver in DATABASE_URL must be normalized to its sync equivalent
# (postgresql+asyncpg -> postgresql+psycopg, sqlite+aiosqlite -> sqlite). Set
# RIGPA_DATABASE_URL explicitly to override the derivation. Each plugin writes
# to its own alembic_version_<plugin> table, so running them in turn is safe.
migrate-plugins:
	@RIGPA_URL="$${RIGPA_DATABASE_URL:-$$(echo "$${DATABASE_URL:-sqlite+aiosqlite:///./rigpa-dev.db}" | sed -e 's/+asyncpg/+psycopg/' -e 's/+aiosqlite//')}"; \
	echo "[migrate-plugins] RIGPA_DATABASE_URL=$$RIGPA_URL"; \
	for p in $(MIGRATION_PLUGINS); do \
		echo "[migrate-plugins] Applying $$p migrations..."; \
		RIGPA_DATABASE_URL="$$RIGPA_URL" uv run alembic --config plugins/$$p/migrations/alembic.ini upgrade head || exit 1; \
	done; \
	echo "[migrate-plugins] All plugin migrations applied."

# migrate-all: full fresh-DB setup — kernel tables + every plugin's tables.
migrate-all: migrate migrate-plugins

test:
	uv run pytest backend/ -x --cov=backend/src --cov-report=term-missing

test-neurolink:
	cd plugins/neurolink && uv run pytest -x

# test-phase-1: run only tests marked @pytest.mark.phase1 (Phase 1 acceptance gates).
# Scoped to backend/ to avoid the conftest collision with plugins/neurolink/tests
# (both define tests.conftest under their own packages). Plugin Phase 1 tests, if
# any, should be invoked separately via their plugin make targets.
test-phase-1:
	cd backend && uv run pytest -q -m "phase1" --tb=short

# test-phase-2: Phase 2 (Knowsys plugin) DoD aggregate.
# Runs the full knowsys plugin test suite (unit, contract, integration,
# cybernetic, chaos per Phase 02 spec §7) plus the MCP server and LMS-loop
# suites. Path-based (not marker-based) because Knowsys tests do not carry
# a ``@pytest.mark.phase2`` marker — the plugin's own test tree IS the
# Phase 2 acceptance surface.
test-phase-2:
	uv run --project . python -m pytest plugins/knowsys/tests/ -q --tb=short

# knowsys-reindex: backfill dense embeddings for notes created before Slice
# 4.5 (or ingested while the embedding provider was unbound). Walks every
# note lacking a notes_embeddings row, embeds it via the bound gnosis
# EmbeddingService, and upserts. Idempotent — safe to re-run.
knowsys-reindex:
	uv run --project . python -m rigpa_knowsys.scripts.reindex_embeddings

lint:
	uv run ruff check .

format-check:
	uv run ruff format --check .

# typecheck: strict on kernel boundaries (kernel/, protocols/, core/);
# default-mode on domains/ where typing is still being hardened.
typecheck:
	uv run mypy --strict backend/src/rigpa/kernel backend/src/rigpa/protocols backend/src/rigpa/core
	uv run mypy backend/src/rigpa/domains

format:
	uv run ruff format backend/src/

# doctor: minimal preflight required by Phase 1 spec §0 item 6.
# Verifies tooling + repo invariants. Exit 0 means the session can proceed.
# Tools provided by the workspace venv (alembic, pre-commit, black) are checked
# via `uv run` so installs via `uv sync` count even if not on the host PATH.
doctor:
	@echo "=== Rigpa-LMS doctor ==="
	@command -v uv >/dev/null 2>&1 || { echo "MISSING: uv (install via https://astral.sh/uv)"; exit 1; }
	@command -v $(RUNTIME) >/dev/null 2>&1 || { echo "MISSING: container runtime ($(RUNTIME))"; exit 1; }
	@uv run --quiet -- pre-commit --version >/dev/null 2>&1 || { echo "MISSING: pre-commit (run 'uv sync' to install)"; exit 1; }
	@uv run --quiet -- alembic --version >/dev/null 2>&1 || { echo "MISSING: alembic (run 'uv sync' to install)"; exit 1; }
	@uv run --quiet -- python -c "import rigpa" 2>/dev/null || { echo "MISSING: rigpa package importable"; exit 1; }
	@test -f IDENTITY.toml      || { echo "MISSING: IDENTITY.toml at repo root"; exit 1; }
	@test -f AGENTS.md          || { echo "MISSING: AGENTS.md at repo root"; exit 1; }
	@test -f SESSION_HANDOFF.md || { echo "MISSING: SESSION_HANDOFF.md at repo root"; exit 1; }
	@test -f LICENSE            || { echo "MISSING: LICENSE at repo root"; exit 1; }
	@echo "doctor: OK"

# backup: Postgres-only dump per ADR-014. Targets the Phase 1 substrate Postgres
# (rigpa-postgres / rigpa_lms DB). Override via env: BACKUP_CONTAINER, BACKUP_DB,
# BACKUP_USER (e.g. to back up the legacy rigpa-postgres-dev / rigpa DB).
BACKUP_CONTAINER ?= rigpa-postgres
BACKUP_DB        ?= rigpa_lms
BACKUP_USER      ?= rigpa
backup:
	@RUNTIME=$(RUNTIME) BACKUP_CONTAINER=$(BACKUP_CONTAINER) BACKUP_DB=$(BACKUP_DB) BACKUP_USER=$(BACKUP_USER) \
	  ./scripts/backup.sh

# restore: re-create the configured DB from a backup produced by `make backup`.
# Usage: make restore BACKUP=backups/rigpa-lms-YYYYMMDD-HHMMSS.sql.gz
restore:
	@test -n "$(BACKUP)" || { echo "Usage: make restore BACKUP=<path/to/backup.sql.gz>"; exit 2; }
	@RUNTIME=$(RUNTIME) BACKUP_CONTAINER=$(BACKUP_CONTAINER) BACKUP_DB=$(BACKUP_DB) BACKUP_USER=$(BACKUP_USER) \
	  ./scripts/restore.sh "$(BACKUP)"

# ---------------------------------------------------------------------------
# Phase 1 substrate (TimescaleDB + Valkey + Grafana OTel LGTM + Qdrant)
# ---------------------------------------------------------------------------
# These targets run the NEW substrate stack defined in infra/{podman,docker}-compose.yml.
# They are separate from `db-up` / `db-down` (legacy compose.dev.yml) and from
# `up` / `down` (systemd quadlet target) so all three can coexist during Phase 1
# migration. Once Phase 2 begins, compose.dev.yml will be removed and `db-up`
# will alias to `substrate-up`.
substrate-up:
	@echo "[substrate-up] runtime=$(RUNTIME) compose=$(COMPOSE) file=$(SUBSTRATE_COMPOSE)"
	$(COMPOSE) -f $(SUBSTRATE_COMPOSE) up -d
	@$(MAKE) --no-print-directory substrate-wait

substrate-down:
	$(COMPOSE) -f $(SUBSTRATE_COMPOSE) down

substrate-ps:
	$(COMPOSE) -f $(SUBSTRATE_COMPOSE) ps

substrate-logs:
	$(COMPOSE) -f $(SUBSTRATE_COMPOSE) logs -f --tail=100

# Poll Postgres readiness up to 60s. Spec §4 B1 verification block.
substrate-wait:
	@echo "[substrate-wait] Waiting up to 60s for rigpa-postgres healthy..."
	@for i in $$(seq 1 60); do \
	  if $(RUNTIME) exec rigpa-postgres pg_isready -U rigpa -d rigpa_lms >/dev/null 2>&1; then \
	    echo "[substrate-wait] postgres healthy ($$i s)"; break; \
	  fi; sleep 1; \
	  if [ $$i -eq 60 ]; then echo "[substrate-wait] TIMEOUT: postgres did not become healthy"; exit 1; fi; \
	done
	@$(RUNTIME) exec rigpa-valkey valkey-cli ping >/dev/null 2>&1 && echo "[substrate-wait] valkey healthy" || echo "[substrate-wait] WARN: valkey not responding"

build:
	podman build -t rigpa-backend:latest backend/

up:
	systemctl --user start rigpa.target

down:
	systemctl --user stop rigpa.target

logs:
	journalctl --user -u rigpa-backend -f

# install-neurolink: install both packages into the ROOT venv (~/.venv).
# All make targets now run from repo root using the root venv so that
# both rigpa core and rigpa-neurolink entry points are visible together.
install-neurolink:
	uv pip install -e backend/
	uv pip install -e plugins/neurolink/

# ---------------------------------------------------------------------------
# Frontend / generated TypeScript SDK pipeline (Phase 2 Slice 2.9)
# ---------------------------------------------------------------------------
# gen-sdk: dump openapi.json from the kernel (in-process via TestClient with
# live-uvicorn fallback) and regenerate frontend/src/sdk/schema.ts using
# openapi-typescript. Committed output is deterministic; CI enforces
# `git diff --exit-code frontend/src/sdk/` after regeneration.
gen-sdk:
	bash scripts/gen-ts-sdk.sh

# frontend-install: install npm deps for the frontend workspace. Uses `npm ci`
# in CI (respects package-lock.json) and `npm install` locally.
frontend-install:
	cd frontend && npm ci --no-audit --no-fund

frontend-typecheck:
	cd frontend && npm run typecheck

frontend-test:
	cd frontend && npm test

# frontend-build: production Vite build. Emits dist/assets/. Slice 2.8
# acceptance requires a separate `plugin-knowsys-*.js` chunk to exist,
# which proves ADR-010 lazy code-splitting is working end-to-end.
frontend-build:
	cd frontend && npm run build

# frontend-verify-chunk: assert the Knowsys plugin chunk exists in the
# production build output. Run this after `frontend-build`.
frontend-verify-chunk:
	@test -d frontend/dist/assets \
	  || { echo "[frontend-verify-chunk] frontend/dist/assets missing; run frontend-build first."; exit 1; }
	@if ls frontend/dist/assets/ | grep -q '^plugin-knowsys-.*\.js$$'; then \
	  echo "[frontend-verify-chunk] OK: knowsys chunk present."; \
	else \
	  echo "[frontend-verify-chunk] FAIL: no plugin-knowsys-*.js chunk in frontend/dist/assets/"; \
	  ls frontend/dist/assets/ || true; \
	  exit 1; \
	fi

# frontend-check: full local gate (install + regen + diff + typecheck + tests + build + chunk check).
# Mirrors what the CI frontend-sdk job runs.
frontend-check: frontend-install gen-sdk
	@git diff --exit-code frontend/src/sdk/ \
	  || { echo "[frontend-check] frontend/src/sdk/ drift; commit the regenerated SDK."; exit 1; }
	$(MAKE) frontend-typecheck
	$(MAKE) frontend-test
	$(MAKE) frontend-build
	$(MAKE) frontend-verify-chunk

.PHONY: test-all
test-all:
	./scripts/test_all.sh
