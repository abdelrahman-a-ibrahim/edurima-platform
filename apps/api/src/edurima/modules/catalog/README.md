# `catalog` module

> Status: data model in place (#72-#74). Built in #12, #92.

## Purpose
Courses and public listing: course and cohort data shown on public pages, pricing in EGP/USD, publishing.

## Features
- `models.py`: `Course` (bilingual title, summary and description; kind live/workshop/recorded (see `docs/glossary.md`); status; prices in EGP and USD minor units).

- `series.py`: series of courses (#323): rules, publishing, and what other modules read.

## Public interface
- `service.py` (other modules may import only this): `get_courses(session, ids)` returns `CourseInfo` dataclasses.
- `router.py`: admin endpoints for series (#324). Bodies are in `schemas.py`.
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Used by: `cohorts` (catalog pages), `billing` (prices, #98).

## Data
`courses`: unique `(tenant_id, slug)`; prices are non-negative integers (minor units). All tables carry `tenant_id`.

`series`: the same texts, status and prices as a course; the price is for the full series. `series_courses`: course, position (unique per series, checked at commit so courses can swap) and an optional level name. A course is in one series at most.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/catalog` (tests are added with the module).

## Admin management (#213)
`admin.py` holds the rules; the endpoints live in `cohorts/admin_router.py` (they need cohort counts): `GET/POST /admin/courses`, `GET/PATCH /admin/courses/{id}`. Courses start as drafts; publishing needs summaries in both languages (`missing_summary`); addresses are unique per tenant (`slug_taken`); a course with cohorts can't change kind (`has_cohorts`). `published_course_ids(kind)` gives the public catalog its kind filter and is archived, never deleted. Edits clear the cached catalog pages of the course's cohorts. Admin writes are logged.

## Series (#323)
- Publishing needs summaries in both languages and at least two courses, all published (`missing_summary`, `series_not_ready`).
- The public functions return a series only while every course in it is published. Archiving one course takes the full series off sale, so nobody pays for a course that is gone.
- Changing the courses of a published series must keep it ready.
- Leaving a series never changes a student's access: enrollments point at courses and groups, not at the series.
- Public pages (#325): `GET /catalog/series` and `/catalog/series/{slug}` are in `cohorts/series_router.py`, because they show open groups. Courses carry a `series` badge (`badges()`).
- `GET /me/series` (#328, same file): the student's series with progress, the next course, and what is missing.
- Admin endpoints: `GET/POST /admin/series`, `GET/PATCH /admin/series/{id}`, `PUT /admin/series/{id}/courses` (the full list in order, with level names). Every change is in the audit log under `series`.
