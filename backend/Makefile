# =============================================================================
# Rigpa v3 — backend/Makefile
# =============================================================================
# All targets run from backend/ with uv.
# Usage:
#   make test          Run full test suite with coverage
#   make lint          ruff + mypy
#   make fmt           ruff format (write)
#   make dev           Start uvicorn in --reload mode
#   make db-up         Start Podman containers (postgres, redis, qdrant, neo4j)
#   make db-down       Stop containers
#   make migrate       Run alembic upgrade head
#   make install       Install runtime deps (uv sync)
#   make install-dev   Install all deps including dev group
#   make clean         Remove __pycache__, .coverage, htmlcov
# =============================================================================

.DEFAULT_GOAL := help

# -- Tools --------------------------------------------------------------------
UV        := uv
PYTHON    := $(UV) run python
PYTEST    := $(UV) run pytest
RUFF      := $(UV) run ruff
MYPY      := $(UV) run mypy
UVICORN   := $(UV) run uvicorn
ALEMBIC   := $(UV) run alembic
PODMAN    := podman

# -- Paths --------------------------------------------------------------------
SRC       := src
TESTS     := tests
COV_MIN   := 80

# -- Default .env for local dev -----------------------------------------------
-include .env
export

# =============================================================================
# Core targets
# =============================================================================

.PHONY: test
test: ## Run full test suite (>=80% coverage required)
	$(PYTEST) \
		--cov=$(SRC)/rigpa \
		--cov-report=term-missing \
		--cov-report=html:htmlcov \
		--cov-fail-under=$(COV_MIN) \
		-v \
		$(TESTS) $(SRC)

.PHONY: test-fast
test-fast: ## Run tests without coverage (faster)
	$(PYTEST) -x -q $(TESTS) $(SRC)

.PHONY: lint
lint: ## ruff check + mypy (zero errors required)
	$(RUFF) check $(SRC) $(TESTS)
	$(MYPY) $(SRC)/rigpa

.PHONY: lint-fix
lint-fix: ## ruff check --fix + format
	$(RUFF) check --fix $(SRC) $(TESTS)
	$(RUFF) format $(SRC) $(TESTS)

.PHONY: fmt
fmt: ## Format with ruff (write changes)
	$(RUFF) format $(SRC) $(TESTS)

.PHONY: fmt-check
fmt-check: ## Check formatting without writing
	$(RUFF) format --check $(SRC) $(TESTS)

# =============================================================================
# Dev server
# =============================================================================

.PHONY: dev
dev: ## Start uvicorn dev server with --reload
	$(UVICORN) rigpa_lms.main:app \
		--reload \
		--host 127.0.0.1 \
		--port 8000 \
		--log-level debug

.PHONY: dev-prod
dev-prod: ## Start uvicorn simulating production (no reload, JSON logs)
	RIGPA_ENV=production \
	$(UVICORN) rigpa_lms.main:app \
		--host 127.0.0.1 \
		--port 8000 \
		--workers 2 \
		--log-level info

# =============================================================================
# Database & containers
# =============================================================================

.PHONY: db-up
db-up: ## Start all infrastructure containers via Podman
	$(PODMAN) network exists rigpa_lms.network || \
		$(PODMAN) network create rigpa_lms.network
	$(PODMAN) run -d --rm \
		--name rigpa-postgres \
		--network rigpa_lms.network \
		-p 127.0.0.1:5432:5432 \
		-e POSTGRES_USER=$${POSTGRES_USER:-rigpa} \
		-e POSTGRES_PASSWORD=$${POSTGRES_PASSWORD:-rigpa-dev} \
		-e POSTGRES_DB=$${POSTGRES_DB:-rigpa_v3} \
		postgres:16-alpine || true
	$(PODMAN) run -d --rm \
		--name rigpa-redis \
		--network rigpa_lms.network \
		-p 127.0.0.1:6379:6379 \
		redis:7-alpine || true
	$(PODMAN) run -d --rm \
		--name rigpa-qdrant \
		--network rigpa_lms.network \
		-p 127.0.0.1:6333:6333 \
		qdrant/qdrant:latest || true
	@echo "\n\xe2\x9c\x93 Infrastructure containers started on rigpa_lms.network"
	@echo "  postgres \xe2\x86\x92 127.0.0.1:5432"
	@echo "  redis    \xe2\x86\x92 127.0.0.1:6379"
	@echo "  qdrant   \xe2\x86\x92 127.0.0.1:6333"

.PHONY: db-down
db-down: ## Stop and remove infrastructure containers
	$(PODMAN) stop rigpa-postgres rigpa-redis rigpa-qdrant 2>/dev/null || true
	@echo "\xe2\x9c\x93 Containers stopped"

.PHONY: migrate
migrate: ## Run alembic upgrade head
	$(ALEMBIC) upgrade head

.PHONY: migrate-down
migrate-down: ## Rollback one migration step
	$(ALEMBIC) downgrade -1

.PHONY: migration
migration: ## Generate a new migration (MSG= required)
	@test -n "$(MSG)" || (echo "ERROR: MSG= is required. Usage: make migration MSG='describe change'" && exit 1)
	$(ALEMBIC) revision --autogenerate -m "$(MSG)"

# =============================================================================
# Installation
# =============================================================================

.PHONY: install
install: ## Install runtime dependencies
	$(UV) sync --no-dev

.PHONY: install-dev
install-dev: ## Install all dependencies including dev group
	$(UV) sync --group dev

# =============================================================================
# Cleanup
# =============================================================================

.PHONY: clean
clean: ## Remove build artifacts and caches
	find . -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name '.pytest_cache' -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name 'htmlcov' -exec rm -rf {} + 2>/dev/null || true
	find . -name '*.pyc' -delete 2>/dev/null || true
	rm -f .coverage coverage.xml
	@echo "\xe2\x9c\x93 Cleaned"

# =============================================================================
# CI convenience
# =============================================================================

.PHONY: ci
ci: install-dev lint test ## Full CI pipeline: install -> lint -> test

# =============================================================================
# Help
# =============================================================================

.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?##' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \\033[36m%-18s\\033[0m %s\\n", $$1, $$2}' \
		| sort
