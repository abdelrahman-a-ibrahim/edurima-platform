# `auth` module

> Status: skeleton. Built in #9, #149-#151.

## Purpose
Accounts and access: sign-up, email verification, login sessions (JWT + rotating refresh tokens), password reset, roles, MFA for admins and instructors.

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
Planned tables: users (with tenants from core). All carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/auth` (tests are added with the module).
