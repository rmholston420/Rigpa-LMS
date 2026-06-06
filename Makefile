.PHONY: install dev dev-only dev-external test test-neurolink lint format build up down logs migrate migrate-gen db-up db-down db-ps

# Detect compose backend: prefer podman-compose, fall back to 'podman compose' (v4+ built-in)
COMPOSE := $(shell command -v podman-compose 2>/dev/null || echo "podman compose")

install:
	./scripts/install.sh

# Standard dev: start Podman containers + uvicorn
# Use this when v2 is NOT running (fresh machine or after docker stop)
dev: db-up
	cd backend && uv run uvicorn rigpa.main:app --reload --port 8000 --log-level debug

# dev-only: skip db-up entirely, just run uvicorn
# Use this when services are already running (e.g. Rigpa-v2 Docker stack on same ports)
dev-only:
	cd backend && uv run uvicorn rigpa.main:app --reload --port 8000 --log-level debug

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
	cd backend && uv run alembic upgrade head

migrate-gen:
	cd backend && uv run alembic revision --autogenerate -m "$(msg)"

test:
	cd backend && uv run pytest -x --cov=src --cov-report=term-missing

test-neurolink:
	cd plugins/neurolink && uv run pytest -x

lint:
	cd backend && uv run ruff check src/
	cd backend && uv run mypy src/

format:
	cd backend && uv run ruff format src/

build:
	podman build -t rigpa-backend:latest backend/

up:
	systemctl --user start rigpa.target

down:
	systemctl --user stop rigpa.target

logs:
	journalctl --user -u rigpa-backend -f

# install-neurolink: install core rigpa package first, then the plugin.
# The plugin imports rigpa.plugins.base at module load time so core must
# be present in the venv before the plugin editable install runs.
install-neurolink:
	uv pip install -e backend/ --project backend
	cd plugins/neurolink && uv pip install -e . --project ../../backend
