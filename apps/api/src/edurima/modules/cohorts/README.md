# `cohorts` module

> Status: data model, public catalog endpoints (#92) and atomic seat accounting (#127, waitlist pending) are done. Built in #28, #29.

## Purpose
Live cohorts: cohorts, sessions, seats and waitlist, join windows and personal Jitsi join tokens, recordings access, attendance.

## Features
- Public catalog (no login): `GET /catalog/cohorts` (keyset-paginated cards) and `GET /catalog/cohorts/{slug}` (description, schedule, effective price, seats left). Only open/full/running cohorts of published courses are visible; cached 30 s in the shared store.
- Atomic seats: `reserve_seat` takes a seat in one UPDATE (flips the cohort to `full` on the last seat); `release_seat` gives it back (reopens a full cohort). Concurrency-tested.
- `models.py`: `Cohort` (seat limit, seats taken, schedule time zone, optional price overrides) and `CohortSession` (position, start time, planned duration, status, private Jitsi room name, private recording key).

## Public interface
- `service.py` (other modules may import only this): `get_cohort`, `list_listed_cohorts`, `get_listed_cohort_by_slug`, `get_schedule`, `reserve_seat`, `release_seat`, `SoldOutError`; returns dataclasses, never ORM objects.
- `router.py`: the public `/catalog` endpoints.
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Uses: `catalog.service.get_courses` (course titles, descriptions, default prices).
- Used by: `billing` (reserve and release seats at checkout, #98).

## Data
`cohorts`: the database refuses overbooking (`seats_taken <= seat_limit`). `cohort_sessions`: unique `(cohort_id, position)` and unique `room_name`. All tables carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/cohorts` (tests are added with the module).
