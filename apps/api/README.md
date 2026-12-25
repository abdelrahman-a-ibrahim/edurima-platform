# Edurima API (`apps/api`)

## Purpose
The backend for the Edurima platform: a **modular monolith** built with FastAPI. It owns all business logic (accounts, cohorts, sessions, orders, payments, notifications) and exposes it over HTTP to the web app (`apps/web`) and, later, to the mobile and desktop apps.

It is **not** responsible for rendering pages (that's `apps/web`) or serving video bytes (object storage and CDN do that).

## Features
- Today: app factory, config, async database layer with read/write sessions, tenant isolation, problem+json errors, request IDs, JSON logs, Prometheus metrics, optional tracing, `/healthz` and `/readyz`, keyset pagination, Alembic migrations.
- Coming (see the [roadmap](../../docs/roadmap.md)): config and module layout (#66), database and tenancy (#67, #68), health and metrics (#70), auth (#9), cohorts (#28), billing (#16), notifications (#20).

## Layout
```
apps/api/
├── pyproject.toml        Dependencies and tool config (ruff, mypy, pytest)
├── src/edurima/
│   ├── __init__.py       Package version
│   ├── main.py           App factory (create_app) and the uvicorn entry point
│   ├── models.py         Registers every module's models for Alembic
│   ├── worker.py         Background worker (python -m edurima.worker)
│   ├── transcoder.py     Video transcoder (python -m edurima.transcoder), needs ffmpeg
│   ├── handlers.py       Registers every module's job handlers
│   ├── preflight.py      Checks a deployment before launch (python -m edurima.preflight)
│   ├── seed.py           Dev/staging seed data
│   ├── demo.py           Small demo data, local only
│   ├── core/             Config, database, tenancy, errors, logging, metrics, health (see core/README.md)
│   └── modules/          One folder per business module (auth, catalog, cohorts, billing,
│                         media, notifications, admin), each with its own README
├── migrations/           Alembic migrations (async); alembic.ini at apps/api/
├── scripts/              export_openapi.py: writes openapi.json for the web client
├── openapi.json          Committed API schema (CI checks it is current)
├── tests/                pytest tests (DB tests skip when no PostgreSQL is reachable)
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
uv run pytest                            # tests with coverage; database tests use "edurima_test" (see below)
uv run pytest -n 4 --dist loadfile       # the same in four processes: each one copies "edurima_test"
uv run ruff check . && uv run ruff format --check .   # lint and format check
uv run mypy                              # strict type checking
uv run lint-imports                      # module boundary contracts
uv run alembic upgrade head              # apply migrations to DATABASE_URL
uv run python scripts/export_openapi.py  # refresh openapi.json after API changes
uv run python -m edurima.seed            # dev/staging seed data (idempotent)
uv run python -m edurima.nextgen         # first courses for ages 9 to 17, as drafts (#372); never changes existing ones
uv run python -m edurima.demo            # small demo data for a local computer (#409); --remove takes it away
```
Database tests commit rows and empty the job queue, so they never use the development database by default. Create theirs once; without it they are skipped:
```sh
docker compose exec postgres createdb -U edurima edurima_test
DATABASE_URL=postgresql+asyncpg://edurima:edurima-dev-only@localhost:5432/edurima_test uv run alembic upgrade head
```

Or run the whole stack with `make dev` from the repository root.
