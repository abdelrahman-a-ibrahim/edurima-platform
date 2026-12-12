# ADR 0001: Modular monolith with portable adapters

- **Status:** accepted
- **Date:** 2026-12-13

## Context
Edurima launches on one free Oracle VM (k3s) but must scale to many more users and may move to AWS or another provider. It will also become a multi-tenant LMS product. The team is small and the first launch is 15 Jan 2027.

## Decision
- One deployable API (FastAPI) split into modules with hard boundaries: each module owns its tables and talks to others through service interfaces or domain events (transactional outbox).
- Ports-and-adapters: storage (S3 API), queue, mailer, payments, cache sit behind interfaces; provider SDKs live only in `adapters/`.
- Stateless pods, horizontal scaling with an HPA, async workers for heavy work.
- PostgreSQL with UUIDv7 ids and `tenant_id` on every table.

## Alternatives considered
- **Microservices from day 1:** too much operational overhead for launch; boundaries plus events give us the option later.
- **Coding directly against provider SDKs:** faster at first, but it would make a move to AWS a rewrite.

## Consequences
- Slightly more code up front (interfaces, adapters, outbox).
- Moving providers or extracting a service becomes configuration plus a new adapter.
- See `docs/architecture/scalability.md` for the full rules.
