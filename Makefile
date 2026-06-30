.PHONY: install dev dev-only dev-external test test-neurolink test-phase-1 lint typecheck format build up down logs migrate migrate-gen db-up db-down db-ps doctor backup

# RUNTIME detection: prefer podman, fall back to docker. CI sets RUNTIME=docker.
RUNTIME ?= $(shell command -v podman >/dev/null 2>&1 && echo podman || echo docker)
# COMPOSE: prefer podman-compose binary, fall back to '<runtime> compose' (built-in v2/v4+)
COMPOSE := $(shell command -v podman-compose 2>/dev/null || echo "$(RUNTIME) compose")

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

test:
	uv run pytest backend/ -x --cov=backend/src --cov-report=term-missing

test-neurolink:
	cd plugins/neurolink && uv run pytest -x

# test-phase-1: run only tests marked @pytest.mark.phase1 (Phase 1 acceptance gates).
test-phase-1:
	uv run pytest -q -m "phase1" --tb=short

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

# backup: Postgres-only dump per ADR-014. Targets the dev container by default.
BACKUP_CONTAINER ?= rigpa-postgres-dev
BACKUP_DB        ?= rigpa
BACKUP_USER      ?= rigpa
backup:
	@mkdir -p backups
	@TIMESTAMP=$$(date +%Y%m%d-%H%M%S); \
	  $(RUNTIME) exec $(BACKUP_CONTAINER) pg_dump -U $(BACKUP_USER) $(BACKUP_DB) | gzip > backups/rigpa-lms-$$TIMESTAMP.sql.gz && \
	  echo "Backup written to backups/rigpa-lms-$$TIMESTAMP.sql.gz"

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
