# =============================================================================
# Vepna — developer tasks
# Requires: Docker (compose v2), GNU Make, Python 3.12 (for local venv tasks).
# On Windows without make/wsl: run the underlying commands directly —
# see README "Quickstart".
# =============================================================================

COMPOSE_FILE := infra/compose/dev.yml
COMPOSE      := docker compose -f $(COMPOSE_FILE)

.PHONY: help dev dev-gpu down logs ps migrate seed test-api-unit test-api-integration \
        lint-api fmt-api typecheck-api lint-web test-web build-web ci-local clean

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sed 's/:.*?## /  ->  /'

dev: ## Start full dev stack (postgres, redis, minio, mailpit, api, web) + migrate
	$(COMPOSE) up --build -d
	@echo "API  -> http://localhost:8000/docs"
	@echo "Web  -> http://localhost:3000"
	@echo "Mail -> http://localhost:8025   MinIO console -> http://localhost:9001"

dev-gpu: ## Dev stack including Ollama (requires NVIDIA GPU + container toolkit)
	$(COMPOSE) --profile gpu up --build -d

down: ## Stop dev stack
	$(COMPOSE) down

logs: ## Tail logs from all services
	$(COMPOSE) logs -f --tail=100

ps: ## List running services
	$(COMPOSE) ps

migrate: ## Run database migrations inside the stack
	$(COMPOSE) run --rm migrate

seed: ## Seed development data (demo schools/users)
	$(COMPOSE) exec api python scripts/seed_dev.py

test-api-unit: ## API unit tests (no services required)
	cd apps/api && .venv/Scripts/python -m pytest -q -m "not integration" || \
	cd apps/api && .venv/bin/python -m pytest -q -m "not integration"

test-api-integration: ## API integration tests (requires TEST_*_DATABASE_URL; use compose db)
	cd apps/api && .venv/Scripts/python -m pytest -q || \
	cd apps/api && .venv/bin/python -m pytest -q

lint-api: ## Ruff lint + format check for API
	cd apps/api && ruff check src tests scripts && ruff format --check src tests scripts

fmt-api: ## Auto-format API code
	cd apps/api && ruff check --fix src tests scripts && ruff format src tests scripts

typecheck-api: ## mypy strict on API source
	cd apps/api && mypy src

lint-web: ## ESLint for web
	cd apps/web && npm run lint

test-web: ## Vitest unit tests for web
	cd apps/web && npm test

build-web: ## Production build of web
	cd apps/web && npm run build

ci-local: ## Run everything CI runs (api quality+tests, web checks)
	$(MAKE) lint-api typecheck-api test-api-unit test-api-integration lint-web test-web

clean: ## Remove local caches and virtualenvs
	rm -rf apps/api/.venv apps/api/.pytest_cache apps/api/.mypy_cache apps/api/.ruff_cache