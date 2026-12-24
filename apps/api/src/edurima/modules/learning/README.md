# `learning` module

> Status: enrollments and access checks (#74, #128), lessons of recorded courses with protected playback (#14). Progress comes next (#15).

## Purpose
Who may access what. An **enrollment** grants one user access to one cohort (live, phase 1) or one course (recorded, phase 2). Every access check (joining a session, watching a recording) asks this module.

## Features
- `models.py`: `Enrollment` (user, exactly one target cohort or course, status active/cancelled/refunded, source paid/manual/free, paying order).

- `lessons.py`: lessons of recorded courses: order, video, release date, weekly release, and `get_watchable`, the one place that decides who may watch.

## Public interface
- `service.py`: `has_cohort_access`, `grant_cohort_access` (idempotent).

## Connections
- Depends on: `edurima.core`.
- Used by: `billing` (creates an enrollment when an order is paid, via the outbox event `OrderPaid`), `cohorts` (join and recording access checks), `admin` (manual enrollments, audited).

## Lessons (#14)
| Endpoint | Who | What |
| --- | --- | --- |
| `GET /lessons/{id}/stream/{master,720p,...}.m3u8` and `/key` | Enrolled students, after the release date | The encrypted stream |
| `GET` / `POST /admin/courses/{id}/lessons` | Admin | List, add at the end |
| `PATCH` / `DELETE /admin/lessons/{id}` | Admin | Edit, delete |
| `PUT /admin/courses/{id}/lessons/order` | Admin | New order (must name every lesson) |
| `PUT /admin/courses/{id}/lessons/release` | Admin | First lesson at a date, then one every N days; or all open now |

Someone who is not enrolled gets `404`, like an unknown lesson. An enrolled student gets `403` with `reason: lesson_locked` and `release_at` before the lesson opens. Access is checked on every playlist and key request, so a refund stops playback within minutes. A video that a lesson uses can't be deleted.

## Data
Personal data (#159): `privacy.py` exports the user's enrollments for `GET /me/export`. Enrollments stay after account deletion, linked only to the anonymised user.

`enrollments`: a CHECK constraint requires exactly one of `cohort_id` / `course_id`; partial unique indexes allow only one **active** enrollment per user per cohort and per course. All rows carry `tenant_id`.

`lessons`: course, position (unique per course, checked at commit so lessons can swap), titles, video, release date.

## Configuration
(none)

## How to test
`uv run pytest tests/test_data_model.py tests/modules/test_lessons.py`

## Admin enrollments (#115)
`admin_router.py`: `GET /admin/cohorts/{id}/enrollments` (names and emails in one batched lookup) and `GET /admin/cohorts/{id}/enrollments.csv`: UTF-8 with BOM so Excel shows Arabic names, dates in the cohort's time zone, and cells starting with `= + - @` prefixed with `'` (CSV injection). Admin only.
