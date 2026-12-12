# `cohorts` module

> Status: data model in place (#72-#74). Built in #28, #29.

## Purpose
Live cohorts: cohorts, sessions, seats and waitlist, join windows and personal Jitsi join tokens, recordings access, attendance.

## Features
- `models.py`: `Cohort` (seat limit, seats taken, schedule time zone, optional price overrides) and `CohortSession` (position, start time, planned duration, status, private Jitsi room name, private recording key).

## Public interface
- `service.py`: functions other modules may call (to be added).
- `router.py`: HTTP endpoints (to be added).
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Used by: (filled in as the module is built).

## Data
`cohorts`: the database refuses overbooking (`seats_taken <= seat_limit`). `cohort_sessions`: unique `(cohort_id, position)` and unique `room_name`. All tables carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/cohorts` (tests are added with the module).
