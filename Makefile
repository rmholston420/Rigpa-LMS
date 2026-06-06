.PHONY: install dev test test-neurolink lint format build up down logs migrate db-up db-down db-ps

# Detect compose backend: prefer podman-compose, fall back to 'podman compose' (v4+ built-in)
COMPOSE := $(shell command -v podman-compose 2>/dev/null || echo "podman compose")

install:
	./scripts/install.sh

dev: db-up
	cd backend && uv run uvicorn rigpa.main:app --reload --port 8000 --log-level debug

db-up:
	$(COMPOSE) -f compose.dev.yml up -d
	@echo "Waiting for Postgres to be ready..."
	@until podman exec rigpa-postgres-dev pg_isready -U rigpa -q 2>/dev/null; do sleep 1; done
	@echo "Postgres is ready."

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

install-neurolink:
	cd plugins/neurolink && uv pip install -e . --project ../../backend
