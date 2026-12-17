# `cohorts` module

> Status: data model, public catalog endpoints (#92) and atomic seat accounting and the waitlist (#127, web UI #130: panel on full cohort pages, held-seat note on checkout) are done. Built in #28, #29.

## Purpose
Live cohorts: cohorts, sessions, seats and waitlist, join windows and personal Jitsi join tokens, recordings access, attendance.

## Features
- Live sessions (#29): `GET /me/cohorts` (the student's cohorts with schedule and join status), `POST /sessions/{id}/join` (personal 5-minute Jitsi JWT; locked display name; staff join as moderators and may enter early), `POST /instructor/sessions/{id}/start` and `/end`. The join window opens 15 minutes before the start and stays open until the instructor ends the session (12 h safety cap). Access requires an active enrollment; others get 404.
- Calendar (#131): `GET /me/cohorts/{id}/calendar.ics` (RFC 5545, stable UIDs, 30-minute alarm, links to the dashboard only).
- Booking closes one hour before the first lecture that isn't cancelled: `reserve_seat` refuses with `booking_closed`, and the catalog sends `booking_closes_at`. Orders placed earlier can still be confirmed (`ignore_closing_time`).
- Reminders (#132): periodic task every minute enqueues one 24 h and one 1 h reminder per student per session (dedupe keys), sent by `notifications`.
- Public catalog (no login): `GET /catalog/cohorts` (keyset-paginated cards; `?kind=live|workshop` for the catalog tabs, each card has the course `kind`) and `GET /catalog/cohorts/{slug}` (description, schedule, effective price, seats left). Only open/full/running cohorts of published courses are visible; cached 30 s in the shared store.
- Atomic seats: `reserve_seat` takes a seat in one UPDATE (flips the cohort to `full` on the last seat); `release_seat` gives it back (reopens a full cohort). Concurrency-tested.
- Waitlist (#127, mechanics in `waitlist.py`): only a full cohort that still takes bookings has one. Students join and see their position (1 = next); joining twice keeps the same place; enrolled students can't join. When a seat frees up (expired checkout, refund, a student leaving with an offer), `release_seat` locks the cohort row and, if anyone waits, keeps the seat taken and holds it for the first in line (`offered`, until `offer_expires_at` = now + `WAITLIST_OFFER_HOURS`, never past booking close) and emails them. Their checkout claims the held seat (`reserve_seat(user_id=...)`); nobody else can buy it because the cohort still looks full. An offer that runs out, or a student who leaves, releases the seat again, so it moves to the next person or back on sale when the queue is empty. A paid student is removed from the queue. If an admin raises the seat limit, the periodic task offers the new seats to the queue first.
- Periodic task `cohorts.waitlist_offers` (every minute, one worker): expires offers past their deadline and offers free seats of open cohorts to waiting students.
- `models.py`: `Cohort` (seat limit, seats taken, schedule time zone, optional price overrides) and `CohortSession` (position, start time, planned duration, status, private Jitsi room name, private recording key).

## Public interface
- `service.py` (other modules may import only this): `get_cohort`, `list_listed_cohorts`, `get_listed_cohort_by_slug`, `get_schedule`, `reserve_seat`, `release_seat`, `join_waitlist`, `leave_waitlist`, `get_waitlist_status`, `expire_waitlist_offers`, `offer_free_seats`, `SoldOutError`, `BookingClosedError`, `WaitlistUnavailableError`, `AlreadyInCohortError`; returns dataclasses, never ORM objects.
- `router.py`: the public `/catalog` endpoints.
- `student_router.py`: `GET/POST/DELETE /cohorts/{id}/waitlist` (logged-in students): place, join, leave.
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Uses: `catalog.service.get_courses` (course titles, descriptions, default prices).
- Uses: `learning.service` (enrollment checks, members), `auth.service` (names and emails), `auth.deps`.
- Uses: `admin.service.record` (every course, cohort and lecture change from the admin router is audited, #153).
- Used by: `billing` (reserve and release seats at checkout, #98; a paid student leaves the waitlist).
- Enqueues: `notifications.send_session_reminder` and `notifications.send_waitlist_offer` jobs.

## Data
`cohorts`: the database refuses overbooking (`seats_taken <= seat_limit`). `cohort_sessions`: unique `(cohort_id, position)` and unique `room_name`. `cohort_waitlist`: one active (`waiting`/`offered`) entry per student and cohort (partial unique index); queue order is `created_at`, then `id`. All tables carry `tenant_id`.

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `JITSI_DOMAIN` | `meet.edurima.com` | Self-hosted Jitsi |
| `JITSI_APP_ID` / `JITSI_APP_SECRET` | dev values | JWT issuer and shared secret (production refuses the dev secret) |
| `WAITLIST_OFFER_HOURS` | `24` | How long a freed seat is held for the next student on the waitlist |
| `JOIN_OPENS_MINUTES_BEFORE` | `15` | When the Join button appears |
| `JOIN_HARD_CLOSE_HOURS_AFTER_END` | `12` | Safety cap if a session is never ended |

## How to test
`uv run pytest tests/modules/test_catalog_and_seats.py tests/modules/test_waitlist.py tests/modules/test_live_sessions.py tests/modules/test_admin_cohorts.py` (the waitlist tests include concurrent releases and buyers).

## Admin management (#113)
`admin_router.py` (admin role only): `GET /admin/courses`, `GET/POST /admin/cohorts`, `GET/PATCH /admin/cohorts/{id}`, `POST /admin/cohorts/{id}/sessions`, `PATCH/DELETE /admin/sessions/{id}`. Rules live in `admin.py`: cohorts start as drafts; publishing needs a scheduled lecture and a price (own or the course's); booked cohorts can't return to draft or drop below their booked seats; opening with no seats left gives `full`; lectures are renumbered by start time; a workshop cohort takes a single lecture (`workshop_single_session`, cancelled ones don't count); started lectures can't change; booked cohorts cancel lectures instead of deleting them. Writes clear the cohort's cached catalog page and the first list page (others refresh within 30 s). Admin writes are logged with the admin's id.
