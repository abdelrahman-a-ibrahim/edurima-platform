# `cohorts` module

> Status: data model, public catalog endpoints (#92) and atomic seat accounting and the waitlist (#127, web UI #130: panel on full cohort pages, held-seat note on checkout) are done. Built in #28, #29.

## Purpose
Live cohorts: cohorts, sessions, seats and waitlist, join windows and personal Jitsi join tokens, recordings access, attendance.

## Features
- Live sessions (#29): `GET /me/cohorts` (the student's cohorts with schedule and join status), `POST /sessions/{id}/join` (personal 5-minute Jitsi JWT; locked display name; staff join as moderators and may enter early), `POST /instructor/sessions/{id}/start` and `/end` (buttons for staff above the live room, #133; instructor routine in [`docs/runbooks/live-session.md`](../../../../../../docs/runbooks/live-session.md)). Staff means admins (every cohort) and the instructors assigned to that cohort (#255); an instructor gets 404 for cohorts they don't teach, and `/me/cohorts` lists the cohorts they teach. The join window opens 15 minutes before the start and stays open until the instructor ends the session (12 h safety cap). Access requires an active enrollment; others get 404.
- Calendar (#131): `GET /me/cohorts/{id}/calendar.ics` (RFC 5545, stable UIDs and a growing `SEQUENCE` so importing the file again moves the events, 30-minute alarm, links to the dashboard only).
- Booking closes one hour before the first lecture that isn't cancelled: `reserve_seat` refuses with `booking_closed`, and the catalog sends `booking_closes_at`. Orders placed earlier can still be confirmed (`ignore_closing_time`).
- Reminders (#132): periodic task every minute enqueues one 24 h and one 1 h reminder per student per session (dedupe keys), sent by `notifications`. The key includes the start time, so a lecture that moved is reminded again for its new time.
- Schedule changes (#423, `changes.py`): when a lecture of a published group is moved, cancelled or added, students and instructors get one `notifications.send_schedule_change` email that lists every change. The periodic task `cohorts.schedule_changes` waits until the group's schedule has been untouched for 10 minutes (2 minutes when a changed lecture is within 3 hours). `cohort_sessions.announced_starts_at` is the time people were told and `changed_at` marks a change nobody heard of yet, so moving a lecture and moving it back sends nothing. Title and length changes, drafts and closed groups send nothing, and a student who joined after a change isn't told about it.
- Public catalog (no login): `GET /catalog/cohorts` (keyset-paginated cards; `?kind=live|workshop` for the catalog tabs, each card has the course `kind`) and `GET /catalog/cohorts/{slug}` (description, schedule, effective price, seats left). Only open/full/running cohorts of published courses are visible; cached 30 s in the shared store.
- Atomic seats: `reserve_seat` takes a seat in one UPDATE (flips the cohort to `full` on the last seat); `release_seat` gives it back (reopens a full cohort). An admin's `reserve_seat(by_admin=True)` also works after booking closed and in a running group, and `move_seat` swaps groups with both rows locked in a fixed order (#434). Concurrency-tested.
- App-only courses (#170): `GET /sessions/{id}/recording` answers `403` with `reason: app_only`, except to admins; `/me/cohorts` says so with `app_only`. Live lectures are not affected.
- Waitlist (#127, mechanics in `waitlist.py`): only a full cohort that still takes bookings has one. Students join and see their position (1 = next); joining twice keeps the same place; enrolled students can't join. When a seat frees up (expired checkout, refund, a student leaving with an offer), `release_seat` locks the cohort row and, if anyone waits, keeps the seat taken and holds it for the first in line (`offered`, until `offer_expires_at` = now + `WAITLIST_OFFER_HOURS`, never past booking close) and emails them. Their checkout claims the held seat (`reserve_seat(user_id=...)`); nobody else can buy it because the cohort still looks full. An offer that runs out, or a student who leaves, releases the seat again, so it moves to the next person or back on sale when the queue is empty. A paid student is removed from the queue. If an admin raises the seat limit, the periodic task offers the new seats to the queue first.
- Group alerts (#371, `alerts.py`): `GET/PUT/DELETE /courses/{id}/alert` for logged-in users (not for recorded courses, which have no groups). The periodic task `cohorts.group_alerts` (every five minutes) looks for courses with a group open for booking, sends one `notifications.send_group_open` email per person, and forgets the request.
- Periodic task `cohorts.waitlist_offers` (every minute, one worker): expires offers past their deadline and offers free seats of open cohorts to waiting students.
- Instructors (#255): admins assign instructor accounts to cohorts by email (`cohort_instructors`). Assignments decide who may run a cohort's live lectures.
- Files of a lecture (#424, `files_router.py`): `GET /sessions/{id}/files` and `GET /session-files/{id}/download` (a short-lived address) for the group's students and staff; `POST /sessions/{id}/files/upload` (signed upload), `POST /sessions/{id}/files` and `DELETE /session-files/{id}` for admins and the group's instructors, audited. Types and size are those of lesson files, at most 20 per lecture. `GET /me/cohorts` lists each lecture's files. Everyone else gets 404. Deleting a lecture deletes its folder in the background.
- Messages to a group (#433, `messages_router.py`): `GET /cohorts/{id}/messages` for the group's students and staff; `PUT /cohorts/{id}/messages/{message_id}` and `DELETE` for admins and the group's instructors, audited. Each message is one `notifications.send_group_message` email per student (the guardian of a child; nobody for a school's account), and stays on the group's card (`/me/cohorts`). The browser chooses the id, so a double click sends once. At most 3 messages per group in 24 hours, deleted ones included; draft and cancelled groups take none. Text only, never HTML.
- Recordings (#163): `GET /sessions/{id}/recording` returns a short-lived signed playback URL (`url`, `expires_at`, `renew_after`) for enrolled students and staff; others get 404, a lecture without a recording gets 404. `/me/cohorts` lectures carry `has_recording`. URLs and keys live in `media.service`.
- Feedback after a lecture (#437, `feedback_router.py`): `PUT /sessions/{id}/feedback` takes a rating from 1 to 5 and a comment from a student who was in the lecture (a stay in `session_attendance`), from its end until a week after it; sending it again changes it. `/me/cohorts` says which lectures wait for an answer. `GET /cohorts/{id}/feedback` gives the group's staff the average and the comments per lecture, from three answers on: no names, no times, no rating next to a comment, and comments in an order that says nothing. `GET /admin/sessions/{id}/feedback` gives admins the names.
- Attendance (#176): Jitsi room events (`webhook_router.py`, `attendance.py`) record each stay per person and lecture. Admins see a report per lecture: attended or absent for every enrolled member, minutes in the room (overlapping stays merged, so reconnects count once), number of joins, first join and last leave, and a "two devices at once" flag. Also as CSV.
- `models.py`: `Cohort` (seat limit, seats taken, schedule time zone, optional price overrides) and `CohortSession` (position, start time, planned duration, status, private Jitsi room name, private recording key).

## Public interface
- `service.py` (other modules may import only this): `get_cohort`, `list_listed_cohorts`, `get_listed_cohort_by_slug`, `get_schedule`, `reserve_seat`, `release_seat`, `join_waitlist`, `leave_waitlist`, `get_waitlist_status`, `expire_waitlist_offers`, `offer_free_seats`, `is_cohort_instructor`, `taught_cohort_ids`, `SoldOutError`, `BookingClosedError`, `WaitlistUnavailableError`, `AlreadyInCohortError`; returns dataclasses, never ORM objects.
- `router.py`: the public `/catalog` endpoints.
- `young_router.py`: public list and pages of courses for ages 9 to 17, and their admin endpoints (#370). Rules are in `catalog/young.py`.
- `access.py`: who may open a group (`ensure_access`) and who may run it (`ensure_teaches`); used by every endpoint about a lecture.
- `student_router.py`: `GET/POST/DELETE /cohorts/{id}/waitlist` (logged-in students): place, join, leave; `GET /sessions/{id}/recording` (signed playback URL, #163).
  A guardian adds `?student_id=` to act for their child; joining the list of a course for ages 9 to 17 follows the same age rules as checkout (#374).
- `webhook_router.py`: `POST /integrations/jitsi/events/occupant/joined`, `/occupant/left`, `/room/created`, `/room/destroyed` (#176). Called by Prosody, not browsers: bearer `JITSI_WEBHOOK_SECRET`, compared in constant time; 401 otherwise. Hidden from OpenAPI. Every accepted call returns 204, also for ignored events (unknown room, guest, unknown user), so Prosody never retries them.
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Uses: `catalog.service.get_courses` (course titles, descriptions, default prices).
- Uses: `learning.service` (enrollment checks, members), `auth.service` (names and emails), `auth.deps`.
- Uses: `admin.service.record` (every course, cohort, lecture and instructor change from the admin router is audited, #153, #255).
- Uses: `auth.service.find_user_by_email` (admin router only, to find the instructor to assign).
- Uses: `media.service` (files of lectures, #424; recording upload, verification, playback URLs and deletion, #163) and the `Storage` dependency from `edurima.core.storage`.
- Used by: `billing` (reserve and release seats at checkout, #98; a paid student leaves the waitlist).
- Enqueues: `notifications.send_session_reminder`, `notifications.send_waitlist_offer`, `notifications.send_schedule_change` and `notifications.send_group_message` jobs.

## Data
Personal data (#159): `privacy.py` exports the user's waitlist entries and attendance (`session_id`, `joined_at`, `left_at`) and answers about lectures for `GET /me/export`. On account deletion its erasers delete the user's attendance rows and answers and leave every active waitlist (freeing a held seat for the next person) and deletes the entries.

`cohorts`: the database refuses overbooking (`seats_taken <= seat_limit`). `cohort_sessions`: unique `(cohort_id, position)` and unique `room_name`. `cohort_waitlist`: one active (`waiting`/`offered`) entry per student and cohort (partial unique index); queue order is `created_at`, then `id`. `cohort_instructors` (#255): unique `(cohort_id, user_id)`, both foreign keys cascade on delete, indexed by `user_id`. `session_attendance` (#176): one row per stay, unique `(session_id, user_id, joined_at)` so repeated events are idempotent; `left_at` is empty while the person is in the room and never earlier than `joined_at`; both foreign keys cascade. `session_feedback` (#437): one row per student and lecture, rating 1 to 5. All tables carry `tenant_id`.

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `JITSI_DOMAIN` | `meet.edurima.com` | Self-hosted Jitsi |
| `JITSI_APP_ID` / `JITSI_APP_SECRET` | dev values | JWT issuer and shared secret (production refuses the dev secret) |
| `JITSI_WEBHOOK_SECRET` | dev value | Bearer token Prosody sends with room events (#176); at least 32 random characters, production refuses the dev value |
| `WAITLIST_OFFER_HOURS` | `24` | How long a freed seat is held for the next student on the waitlist |
| `JOIN_OPENS_MINUTES_BEFORE` | `15` | When the Join button appears |
| `JOIN_HARD_CLOSE_HOURS_AFTER_END` | `12` | Safety cap if a session is never ended |

## How to test
`uv run pytest tests/modules/test_catalog_and_seats.py tests/modules/test_waitlist.py tests/modules/test_live_sessions.py tests/modules/test_admin_cohorts.py tests/modules/test_recordings.py tests/modules/test_attendance.py tests/modules/test_feedback.py` (the waitlist tests include concurrent releases and buyers).

## Admin management (#113)
`admin_router.py` (admin role only): `GET /admin/courses`, `GET/POST /admin/cohorts`, `GET/PATCH /admin/cohorts/{id}`, `POST /admin/cohorts/{id}/copy` (#447: a draft with the same lectures, seats, prices and instructors; every lecture moves by the days between the two start dates and keeps its local time; `past_date` 400), `POST /admin/cohorts/{id}/sessions`, `PATCH/DELETE /admin/sessions/{id}`, `POST /admin/cohorts/{id}/instructors` (by email; `unknown_user` 400, `not_instructor` and `already_assigned` 409) and `DELETE /admin/cohorts/{id}/instructors/{user_id}` (#255; the cohort detail lists `instructors`). Rules live in `admin.py`: cohorts start as drafts; publishing needs a scheduled lecture and a price (own or the course's); booked cohorts can't return to draft or drop below their booked seats; opening with no seats left gives `full`; lectures are renumbered by start time; a workshop cohort takes a single lecture (`workshop_single_session`, cancelled ones don't count); a draft can become `private` for the classes of an organisation (#383): never listed, never sold, keeps its course, and ends only as completed or cancelled (`private_group`); started lectures can't change; booked cohorts cancel lectures instead of deleting them. Writes clear the cohort's cached catalog page and the first list page (others refresh within 30 s). Admin writes are logged with the admin's id.

Recordings (#163, admin role): `POST /admin/sessions/{id}/recording/upload` returns a presigned PUT (`key`, `url`, required `headers`, `expires_at`); the browser uploads the MP4 straight to storage. `PUT /admin/sessions/{id}/recording` with that `key` verifies the file (right prefix, exists, `video/mp4`, at most `RECORDING_MAX_BYTES`; a bad file is deleted and refused with 400), attaches it, deletes any older file and audits `session.recording.attach`. `DELETE /admin/sessions/{id}/recording` deletes the file and audits `session.recording.remove`. Deleting a lecture also deletes its recording. `AdminSessionOut` has `has_recording`.

Live rooms with students aged 9 to 17 (#375): `POST /sessions/{id}/join` answers `young: true`, and the ticket of every student in that room carries a short name (`core.names.short_name`) and no email. Staff keep their full name.

## Attendance (#176)
How it works: the Jitsi JWT (`live.py`) puts the user's id in `context.user.id`. Prosody's `event_sync_component` (from [jitsi-contrib/prosody-plugins](https://github.com/jitsi-contrib/prosody-plugins/tree/main/event_sync)) posts room and occupant events to the API. `attendance.record_stay` upserts one row per stay; a "left" event without its "joined" still records the stay. `close_room` ends stays left open when the room is destroyed. The report (`attendance_report`) merges overlapping stays, ends open stays at the lecture's end (or now), and lists enrolled members first.

Admin (admin role): `GET /admin/sessions/{id}/attendance` (JSON) and `GET /admin/sessions/{id}/attendance.csv` (UTF-8 with BOM, cohort time zone, formula-like cells neutralised by `core.spreadsheet.safe_cell`). The web page is `/[lang]/admin/cohorts/{id}/lectures/{sessionId}/attendance`, linked from each started lecture.

Prosody setup: the plugin, its config and the secret are deployed with Jitsi, see [`infra/k8s/platform/jitsi/README.md`](../../../../../../infra/k8s/platform/jitsi/README.md). XMPP lower-cases room names, so rooms are matched ignoring case.

The module retries only on 5xx or network errors, which is why the API answers 204 for events it ignores.
