# Scalability and portability principles

These rules are **binding** for all code and infrastructure in this repository. The goal: when users grow 100×, or we move from the free Oracle VM to AWS (or anywhere else), we change **configuration and adapters, not application code**.

## 1. Portability: never lock into one provider

Application code depends only on **portable interfaces**. Each provider-specific piece lives behind an adapter, and the adapter is chosen by configuration.

| Concern | Portable interface we code against | Today (free) | Scale-up / AWS option |
| --- | --- | --- | --- |
| Compute | Kubernetes API + Helm charts + OCI images (arm64 + amd64) | k3s on Oracle VM | EKS, GKE, AKS |
| Database | PostgreSQL wire protocol, SQLAlchemy, Alembic | CloudNativePG on k3s | RDS / Aurora PostgreSQL |
| Object storage | S3 API (boto3 / aioboto3) | Cloudflare R2 | S3 + CloudFront |
| Cache / rate limits | Redis protocol | Valkey on k3s | ElastiCache |
| Background jobs / events | Our `queue` port (enqueue, consume) | Postgres-backed queue | SQS, Kafka / MSK |
| Email | Our `mailer` port | SMTP (Brevo) | SES |
| Payments | Our `PaymentProvider` port | InstaPay (manual), Paymob | + Paddle, others |
| Secrets | Kubernetes Secrets (env vars in the app) | Sealed Secrets | External Secrets + AWS Secrets Manager |
| DNS / TLS | Terraform modules, cert-manager | Cloudflare, Let's Encrypt | Route 53, ACM |
| Observability | OpenTelemetry + Prometheus exposition format | Prometheus, Grafana, Loki | Managed Prometheus, Grafana Cloud, Datadog |

**Rule:** no vendor SDK (`boto3`, Paymob client and so on) is imported outside an `adapters/` package. Domain code imports only the port (an interface/protocol).

Terraform is split into **provider modules** (`infra/terraform/oci`, later `infra/terraform/aws`) behind the same outputs (cluster endpoint, bucket names, DB URL), so a migration is a new module, not a rewrite.

## 2. Stateless services, horizontal scale

- API and web pods keep **no local state**: no sessions in memory, no files on local disk. Sessions are tokens; files go to object storage; caches go to Redis.
- Config comes only from environment variables (12-factor).
- Every deployment can run **N replicas** behind the ingress, with a HorizontalPodAutoscaler, readiness and liveness probes, PodDisruptionBudgets and graceful shutdown.
- Heavy or slow work (emails, reminders, video transcoding, webhooks fan-out) **never runs in the request path**. It goes to the queue and runs in separate worker deployments that scale independently.

## 3. Data layer built to grow

- **IDs:** UUIDv7, which is time-ordered, index-friendly, safe to expose, and avoids a global sequence bottleneck. No auto-increment IDs in URLs.
- **Row-level security** (#37) and `citext`: an index on an email works only because the cluster marks citext's functions leakproof at creation (`infra/k8s/platform/cloudnative-pg`). A managed Postgres without a superuser (RDS) can't: there, store emails in lower case as `text` first.
- **`tenant_id` on every table** and in every composite index that serves tenant queries. This keeps multi-tenancy, partitioning and sharding possible later.
- **Connection pooling:** PgBouncer in front of Postgres; the app uses small pools.
- **Read/write split ready:** repositories take a `read` or `write` session, so read replicas are a config change.
- **Zero-downtime migrations:** expand → migrate data → contract. Never rename or drop a column in the same release that stops using it.
- **Pagination:** cursor-based (keyset), never `OFFSET` on large tables.
- **Large tables** (orders, events, progress): designed with time-based partitioning in mind; indexes reviewed before launch.
- **Idempotency keys** on all write endpoints that can be retried (checkout, webhooks).

## 4. Modular monolith with hard boundaries

The API is one deployable service split into modules (`auth`, `catalog`, `cohorts`, `billing`, `media`, `notifications`, `admin`, `core`).

- A module **owns its tables**. Other modules never query them directly; they call that module's **service interface** or react to its **events**.
- Cross-module side effects go through **domain events** written with the **transactional outbox** pattern (event saved in the same DB transaction, then published to the queue). When a module must become its own service, its events already flow over the queue.
- Module boundaries are checked in CI (import-linter), so the boundaries can't quietly erode.

## 5. Edge and caching

- Public pages (catalog, cohort pages) are server-rendered with cache headers and served through the CDN; personalised data loads client-side.
- Media is never served by the API: clients get short-lived signed URLs straight to object storage/CDN.
- API responses for public, read-heavy endpoints are cached in Redis with explicit invalidation on writes.

## 6. Protect the system

- Rate limits per IP and per user (stored in Redis, so they work across replicas).
- Timeouts, retries with backoff and circuit breakers on every external call (payments, email, storage).
- Webhooks are verified, deduplicated and processed asynchronously.

## 7. Know when to scale

- SLOs from day 1: API p95 < 300 ms, availability 99.5% at launch.
- Dashboards and alerts on latency, error rate, saturation (CPU, memory, DB connections, queue depth).
- Load tests (k6) before launch and before each major marketing push.

## Scale-up path

| Stage | Trigger | Move |
| --- | --- | --- |
| Launch | — | 1 free VM, k3s, everything in-cluster |
| Growth | First paying cohort, or CPU > 60% sustained | Paid VM(s), 2+ k3s nodes, Postgres replica |
| Scale | Thousands of concurrent students | EKS/GKE, managed Postgres (Aurora/RDS), managed Redis, SQS/Kafka for the queue |
| LMS product | Multiple academies | Per-tenant limits, RLS enforcement, possible tenant sharding, extract hot modules into services |

Each move is documented as an ADR in `docs/adr/`.
