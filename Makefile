# -----------------------------------------------------------------------------
# Developer shortcuts. Run `make help` to list targets.
# Each target delegates to the app's own tooling (uv for the API, pnpm for web).
# -----------------------------------------------------------------------------
.DEFAULT_GOAL := help
.PHONY: help setup dev down logs test test-api test-web lint lint-api lint-web fmt typecheck build-images seal

help: ## List all targets with a short description
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: ## Install all dependencies and git hooks (first-time setup)
	cd apps/api && uv sync
	pnpm install
	uvx pre-commit install --hook-type pre-commit --hook-type commit-msg
	@test -f .env || cp .env.example .env

dev: ## Start the full local stack (Postgres, Valkey, Mailpit, API, web)
	@test -f .env || cp .env.example .env
	docker compose up --build

down: ## Stop the local stack
	docker compose down

logs: ## Follow logs of the local stack
	docker compose logs -f

test: test-api test-web ## Run all tests

test-api: ## API tests with coverage
	cd apps/api && uv run pytest

test-web: ## Web unit tests
	pnpm --filter @edurima/web test

lint: lint-api lint-web ## Lint everything

lint-api: ## Ruff lint + format check + strict mypy
	cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run mypy

lint-web: ## ESLint, Prettier check and TypeScript check
	pnpm --filter @edurima/web lint && pnpm --filter @edurima/web format:check && pnpm --filter @edurima/web typecheck

fmt: ## Auto-format all code
	cd apps/api && uv run ruff format . && uv run ruff check --fix .
	pnpm --filter @edurima/web format

build-images: ## Build production images locally
	docker build --target prod -t edurima-api:local apps/api
	docker build --target prod -t edurima-web:local -f apps/web/Dockerfile .

seal: ## Seal an env file: make seal NS=prod NAME=edurima-api ENV=.secrets/x.env OUT=path.yaml
	infra/k8s/platform/sealed-secrets/seal.sh "$(NS)" "$(NAME)" "$(ENV)" "$(OUT)"
