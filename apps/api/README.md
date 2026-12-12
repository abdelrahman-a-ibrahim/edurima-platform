# Edurima API (`apps/api`)

## Purpose
The backend for the Edurima platform: a **modular monolith** built with FastAPI. It owns all business logic (accounts, cohorts, sessions, orders, payments, notifications) and exposes it over HTTP to the web app (`apps/web`) and, later, to the mobile and desktop apps.

It is **not** responsible for rendering pages (that's `apps/web`) or serving video bytes (object storage and CDN do that).

## Features
- Today: application factory and a root status endpoint (`GET /`).
- Coming (see the [roadmap](../../docs/roadmap.md)): config and module layout (#66), database and tenancy (#67, #68), health and metrics (#70), auth (#9), cohorts (#28), billing (#16), notifications (#20).

## Layout
```
apps/api/
├── pyproject.toml        Dependencies and tool config (ruff, mypy, pytest)
├── src/edurima/
│   ├── __init__.py       Package version
│   ├── main.py           App factory (create_app) and the uvicorn entry point
│   ├── core/             (#66) config, database, tenancy, queue, cache, logging
│   └── modules/          (#66) one folder per business module, each with its own README
├── tests/                pytest tests
└── Dockerfile            Production and development images
```

## Public interface
- HTTP API, documented automatically at `/docs` (Swagger UI) and `/openapi.json`.
- The OpenAPI schema is exported in CI and used to generate the web client (#71).

## Connections
- **Used by:** `apps/web` (browser and server-side rendering), later the mobile and desktop apps.
- **Depends on:** PostgreSQL (via PgBouncer), Valkey/Redis, object storage (S3 API), SMTP, payment providers. All external services are reached through adapters only (see [scalability rules](../../docs/architecture/scalability.md)).

## Configuration
Environment variables only (12-factor). The full list is in the repository's `.env.example` and is documented per module as modules are added.

## How to run and test
```sh
cd apps/api
uv sync                                  # install dependencies into .venv
uv run uvicorn edurima.main:app --reload # run locally on http://localhost:8000
uv run pytest                            # tests with coverage
uv run ruff check . && uv run ruff format --check .   # lint and format check
uv run mypy                              # strict type checking
```
Or run the whole stack with `make dev` from the repository root.
