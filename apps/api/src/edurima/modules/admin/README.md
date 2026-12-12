# `admin` module

> Status: skeleton. Built in #21, #153.

## Purpose
Admin-only endpoints that orchestrate other modules' services (never their tables), plus the audit log.

## Features
- (none yet)

## Public interface
- `service.py`: functions other modules may call (to be added).
- `router.py`: HTTP endpoints (to be added).
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Used by: (filled in as the module is built).

## Data
Planned tables: audit_log. All carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/admin` (tests are added with the module).
