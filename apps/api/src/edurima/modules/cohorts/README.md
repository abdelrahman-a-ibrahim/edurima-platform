# `cohorts` module

> Status: skeleton. Built in #28, #29.

## Purpose
Live cohorts: cohorts, sessions, seats and waitlist, join windows and personal Jitsi join tokens, recordings access, attendance.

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
Planned tables: cohorts, sessions, attendance. All carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/cohorts` (tests are added with the module).
