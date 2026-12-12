# `catalog` module

> Status: data model in place (#72-#74). Built in #12, #92.

## Purpose
Courses and public listing: course and cohort data shown on public pages, pricing in EGP/USD, publishing.

## Features
- `models.py`: `Course` (bilingual title, summary and description; kind live/recorded; status; prices in EGP and USD minor units).

## Public interface
- `service.py`: functions other modules may call (to be added).
- `router.py`: HTTP endpoints (to be added).
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Used by: (filled in as the module is built).

## Data
`courses`: unique `(tenant_id, slug)`; prices are non-negative integers (minor units). All tables carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/catalog` (tests are added with the module).
