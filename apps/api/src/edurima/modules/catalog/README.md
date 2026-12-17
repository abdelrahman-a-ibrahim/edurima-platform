# `catalog` module

> Status: data model in place (#72-#74). Built in #12, #92.

## Purpose
Courses and public listing: course and cohort data shown on public pages, pricing in EGP/USD, publishing.

## Features
- `models.py`: `Course` (bilingual title, summary and description; kind live/workshop/recorded (see `docs/glossary.md`); status; prices in EGP and USD minor units).

## Public interface
- `service.py` (other modules may import only this): `get_courses(session, ids)` returns `CourseInfo` dataclasses.
- `router.py`: HTTP endpoints (to be added).
- `events.py`: domain events published through the outbox (to be added).

## Connections
- Depends on: `edurima.core` (config, db, tenancy, errors, logging).
- Used by: `cohorts` (catalog pages), `billing` (prices, #98).

## Data
`courses`: unique `(tenant_id, slug)`; prices are non-negative integers (minor units). All tables carry `tenant_id`.

## Configuration
(none yet)

## How to test
`uv run pytest tests/modules/catalog` (tests are added with the module).

## Admin management (#213)
`admin.py` holds the rules; the endpoints live in `cohorts/admin_router.py` (they need cohort counts): `GET/POST /admin/courses`, `GET/PATCH /admin/courses/{id}`. Courses start as drafts; publishing needs summaries in both languages (`missing_summary`); addresses are unique per tenant (`slug_taken`); a course with cohorts can't change kind (`has_cohorts`). `published_course_ids(kind)` gives the public catalog its kind filter and is archived, never deleted. Edits clear the cached catalog pages of the course's cohorts. Admin writes are logged.
