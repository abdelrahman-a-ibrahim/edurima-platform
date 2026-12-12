# `auth` module

> Status: data model in place (#72-#74). Built in #9, #149-#151.

## Purpose
Accounts and access: sign-up, email verification, login sessions (JWT + rotating refresh tokens), password reset, roles, MFA for admins and instructors.

## Features
- `models.py`: `User` (email unique per tenant, case-insensitive; argon2id `password_hash`; role student/instructor/admin; locale; email verification; MFA fields).
- `passwords.py`: `hash_password`, `verify_password`, `needs_rehash` (argon2id).

## Public interface
- `service.py`: functions other modules may call (to be added).
- `router.py`: HTTP endpoints (to be added).
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Used by: (filled in as the module is built).

## Data
`users`: one row per account. Unique `(tenant_id, email)`; `role` and `locale` limited by CHECK constraints. All tables carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/auth` (tests are added with the module).
