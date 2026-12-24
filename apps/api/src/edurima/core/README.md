# `core`: shared infrastructure

## Purpose
Cross-cutting building blocks every business module uses: configuration, the database layer, tenancy, errors, logging, request middleware, observability, health checks, IDs and pagination.

`core` contains **no business rules** and never imports from `edurima.modules`.

## Features
| File | What it provides |
| --- | --- |
| `config.py` | `Settings` from environment variables (12-factor); `get_settings()` |
| `ids.py` | `new_id()`: UUIDv7 primary keys (time-ordered, safe to expose) |
| `logging.py` | JSON structured logs (structlog) with request ID, tenant and user context |
| `db/base.py` | `Base`, `IdMixin`, `TimestampMixin`, `TenantMixin`, stable constraint naming |
| `db/session.py` | Async engines for write (primary) and read (replica or primary) |
| `db/wait.py` | `connect_with_retry`: first database connection of one-shot jobs (migrations); retries network errors for up to 60 s, because k3s may refuse a new pod's first connections (#309) |
| `db/deps.py` | FastAPI dependencies `WriteSession`, `ReadSession` (one transaction per request) |
| `tenancy.py` | Current-tenant context variable; `current_tenant()` raises if missing |
| `repository.py` | `TenantRepository`: every query and insert is scoped to the current tenant; keyset pagination |
| `pagination.py` | Opaque cursors and `Page` |
| `errors.py` | `AppError` hierarchy and RFC 7807 problem+json handlers (no internals leaked) |
| `middleware.py` | Request ID (`X-Request-ID`) and tenant binding for every request |
| `security.py` | Origin guard (403 `origin_not_allowed` for any browser `Origin` outside `CORS_ORIGINS`) and security headers on every response: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, a `default-src 'none'` CSP, COOP/CORP, HSTS when `COOKIE_SECURE`, `Cache-Control: no-store` unless an endpoint sets its own (#121) |
| `observability.py` | Prometheus RED metrics, `/metrics` (on the internal `METRICS_PORT` listener when set, #116), optional OpenTelemetry tracing |
| `tenants/models.py` | `Tenant`: the academies using the platform (Edurima = tenant #1) |
| `db/types.py` | `CaseInsensitiveText` (citext) and `one_of()` CHECK-constraint helper |
| `queue/` | Transactional outbox, PostgreSQL job queue, handler registry, retention purge (see `queue/README.md`) |
| `privacy.py` | Registry of personal-data exporters and erasers that modules plug into (`GET /me/export`, `POST /me/delete`, #159) |
| `cache/` | Key-value store port (Valkey or memory), resilient Valkey wrapper and distributed rate limiter (see `cache/README.md`) |
| `storage.py` | `ObjectStorage` port (presigned PUT/GET, `head`, `delete`) for private files; `MemoryStorage` for tests; `create_storage()` picks the S3 adapter (`edurima.adapters.s3`) or memory; FastAPI dependency `Storage` (#163) |
| `antivirus.py` | `VirusScanner` port for uploaded files; `create_scanner()` picks ClamAV (`edurima.adapters.clamav`) or a test scanner that knows only the EICAR file (#152) |
| `identity.py` | `IdentityProvider` port (OpenID Connect); `create_google_provider()` returns Google (`edurima.adapters.google`) or `None` when it is not configured (#82) |
| `health.py` | `/healthz` (liveness) and `/readyz` (database reachable; Valkey reported, never decisive) |

Production (`EDURIMA_ENV=prod`) turns off `/docs`, `/redoc` and `/openapi.json`; the web client is generated from the committed `openapi.json` instead.

## Public interface
Business modules may import anything listed above. Typical use:
```python
from edurima.core.db.base import Base, IdMixin, TimestampMixin, TenantMixin
from edurima.core.db.deps import WriteSession
from edurima.core.repository import TenantRepository
from edurima.core.errors import NotFoundError
```

## Connections
- **Used by:** `edurima.main` (app assembly) and every module under `edurima.modules`.
- **Depends on:** PostgreSQL (via `DATABASE_URL`), an S3-compatible bucket (via `S3_*`), optionally an OTLP collector.

## Data
Owns the `tenants` table. Every other table references it through `TenantMixin` (`tenant_id`, `ON DELETE RESTRICT`).

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `EDURIMA_ENV` | `local` | `local`, `test`, `staging` or `prod` |
| `LOG_LEVEL` / `LOG_PRETTY` | `INFO` / `false` | Log level; human-readable logs locally |
| `DATABASE_URL` | local dev URL | Primary database (PgBouncer in Kubernetes) |
| `DATABASE_READ_URL` | unset | Optional read replica |
| `MIGRATION_DATABASE_URL` | unset | Direct Postgres URL for Alembic when `DATABASE_URL` goes through PgBouncer (#136); falls back to `DATABASE_URL` |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `5` | Per-pod pool (kept small on purpose) |
| `DEFAULT_TENANT_ID` | Edurima's tenant | Tenant for every request until #37 |
| `REDIS_URL` | unset | Valkey/Redis; required in production |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Browser origins allowed to call the API with cookies; any other `Origin` gets 403. Production requires exact `https://` origins (no `*`) |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | unset | Enables tracing when set |
| `METRICS_PORT` | `0` | When set, `/metrics` is served only on this internal port and the public app returns 404 for it (#116). The chart sets `9100` |
| `STORAGE_BACKEND` | `s3` | `s3` (MinIO locally, Cloudflare R2 or AWS S3) or `memory` (tests only; production refuses it) |
| `S3_ENDPOINT_URL` | `http://localhost:9000` | S3 API endpoint the API calls |
| `S3_PUBLIC_ENDPOINT_URL` | unset | Endpoint browsers use in signed URLs, when it differs from the internal one |
| `S3_REGION` / `S3_BUCKET` | `us-east-1` / `edurima-private` | Region (`auto` for R2) and the private bucket |
| `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` | dev values | Bucket credentials (production refuses the dev secret) |
| `ANTIVIRUS_BACKEND` | `test-string` | `clamd` (required in production) or `test-string`, which flags only the EICAR test file (#152) |
| `CLAMD_HOST` / `CLAMD_PORT` | `localhost` / `3310` | Where the worker reaches ClamAV |

## How to test
`uv run pytest tests/core`. Database tests need `DATABASE_URL` pointing at a disposable PostgreSQL; they are skipped when none is reachable.
