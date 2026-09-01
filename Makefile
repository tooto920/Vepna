# =============================================================================
# Vepna — developer tasks
# Requires: Docker (compose v2), GNU Make, Python 3.12 (for local venv tasks).
# On Windows without make/wsl: run the underlying commands directly —
# see README "Quickstart".
# =============================================================================

COMPOSE_FILE := infra/compose/dev.yml
COMPOSE      := docker compose --env-file .env -f $(COMPOSE_FILE)

.PHONY: help dev down logs ps compose-check migrate seed test-api-unit test-api-integration \
        lint-api fmt-api typecheck-api lint-web typecheck-web test-web build-web e2e ci-local clean

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sed 's/:.*?## /  ->  /'

dev: ## Start full dev stack (postgres, redis, api, web) + migrate
	$(COMPOSE) up --build -d
	@echo "API  -> http://localhost:8000/docs"
	@echo "Web  -> http://localhost:3000"

down: ## Stop dev stack
	$(COMPOSE) down

logs: ## Tail logs from all services
	$(COMPOSE) logs -f --tail=100

ps: ## List running services
	$(COMPOSE) ps

compose-check: ## Validate the resolved local Compose configuration
	$(COMPOSE) config --quiet

migrate: ## Run database migrations inside the stack
	$(COMPOSE) run --rm migrate

seed: ## Seed development data (requires VEPNA_DEV_SEED_PASSWORD=...)
	$(COMPOSE) run --rm -e VEPNA_DEV_SEED_PASSWORD="$(VEPNA_DEV_SEED_PASSWORD)" migrate python scripts/seed_dev.py

test-api-unit: ## API unit tests (no services required)
	cd apps/api && .venv/Scripts/python -m pytest -q -m "not integration" || \
	cd apps/api && .venv/bin/python -m pytest -q -m "not integration"

test-api-integration: ## API full test suite (live integration is skipped without a DB URL)
	cd apps/api && .venv/Scripts/python -m pytest -q || \
	cd apps/api && .venv/bin/python -m pytest -q

lint-api: ## Ruff lint + format check for API
	cd apps/api && ruff check src tests alembic scripts && ruff format --check src tests scripts

fmt-api: ## Auto-format API code
	cd apps/api && ruff check --fix src tests alembic scripts && ruff format src tests scripts

typecheck-api: ## mypy strict on API source
	cd apps/api && mypy src

lint-web: ## ESLint for web
	cd apps/web && npm run lint

typecheck-web: ## TypeScript validation for web and Playwright specs
	cd apps/web && npm run typecheck

test-web: ## Vitest unit tests for web
	cd apps/web && npm test

build-web: ## Production build of web
	cd apps/web && npm run build

e2e: ## Run the real browser workflow against the already running seeded stack
	cd apps/web && VEPNA_E2E_DEMO_PASSWORD="$(VEPNA_DEV_SEED_PASSWORD)" npm run test:e2e

ci-local: ## Run service-independent quality gates
	$(MAKE) lint-api typecheck-api test-api-unit lint-web typecheck-web test-web build-web

clean: ## Remove local caches and virtualenvs
	rm -rf apps/api/.venv apps/api/.pytest_cache apps/api/.mypy_cache apps/api/.ruff_cache
