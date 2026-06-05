.PHONY: install dev test test-neurolink lint format build up down logs migrate db-up db-down

install:
	./scripts/install.sh

dev: db-up
	cd backend && uv run uvicorn rigpa.main:app --reload --port 8000 --log-level debug

db-up:
	podman-compose -f compose.dev.yml up -d

db-down:
	podman-compose -f compose.dev.yml down

migrate:
	cd backend && uv run alembic upgrade head

test:
	uv run pytest -x --cov=backend/src --cov-report=term-missing

test-neurolink:
	cd plugins/neurolink && uv run pytest -x

lint:
	uv run ruff check .
	uv run mypy backend/src

format:
	uv run ruff format .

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
