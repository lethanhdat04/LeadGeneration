# Lead Pipeline — operator commands.
#
# The headline command is `make demo`: spins up Postgres, runs migrations,
# seeds with synthetic data, runs the full AI pipeline with mocked Claude,
# and opens the dashboard at localhost:3000. No API keys required.

.PHONY: help install backend-install dashboard-install \
        demo db-up db-down db-reset db-shell \
        migrate seed-demo run-pipeline-demo \
        backend dashboard test lint typecheck format clean

PYTHON       ?= python3
VENV         ?= .venv
PIP          := $(VENV)/bin/pip
PY           := $(VENV)/bin/python
# Host port for the demo Postgres container. We default to 54322 (not
# 5432) so the demo never collides with a system Postgres install. Override
# with `PG_HOST_PORT=5432 make demo` if you want the canonical port.
PG_HOST_PORT ?= 54322
DATABASE_URL := postgresql://postgres:postgres@localhost:$(PG_HOST_PORT)/leads
export PG_HOST_PORT

help: ## Show this help message
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
install: backend-install dashboard-install ## Install backend + dashboard deps

backend-install: ## Create venv and install backend deps
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e "backend[dev]"

dashboard-install: ## Install dashboard deps
	cd dashboard && npm install

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
db-up: ## Start Postgres in docker
	docker compose up -d postgres
	@echo "Waiting for Postgres to be healthy..."
	@until docker compose exec -T postgres pg_isready -U postgres -q; do sleep 1; done
	@echo "Postgres ready."

db-down: ## Stop Postgres
	docker compose down

db-reset: ## Drop volume and restart Postgres
	docker compose down -v
	$(MAKE) db-up

db-shell: ## Open psql shell
	docker compose exec postgres psql -U postgres -d leads

migrate: ## Apply pending migrations
	cd backend && DATABASE_URL=$(DATABASE_URL) \
		$(abspath $(PY)) -m src.cli migrate

# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------
demo: ## Full demo: db + migrations + pipeline + dashboard, opens browser
	@./scripts/demo.sh

run-pipeline-demo: ## Run the pipeline once with synthetic data (assumes DB up)
	cd backend && DEMO_MODE=true DATABASE_URL=$(DATABASE_URL) \
		$(abspath $(PY)) -m src.cli demo --lead-count 50

backend: ## Run the backend dev server (assumes DB up)
	cd backend && DATABASE_URL=$(DATABASE_URL) \
		$(abspath $(PY)) -m src.cli serve --reload

dashboard: ## Run the dashboard dev server
	cd dashboard && npm run dev

# ---------------------------------------------------------------------------
# Quality
# ---------------------------------------------------------------------------
test: ## Run backend test suite
	cd backend && $(abspath $(PY)) -m pytest --cov=src --cov-report=term-missing

lint: ## Lint backend
	cd backend && $(abspath $(VENV))/bin/ruff check src tests

typecheck: ## Typecheck backend
	cd backend && $(abspath $(VENV))/bin/mypy src

format: ## Format backend
	cd backend && $(abspath $(VENV))/bin/ruff format src tests

clean: ## Remove caches
	rm -rf $(VENV) backend/.pytest_cache backend/.ruff_cache backend/.mypy_cache \
	       backend/.coverage backend/htmlcov dashboard/.next dashboard/node_modules
