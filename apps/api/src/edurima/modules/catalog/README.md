# `catalog` module

> Status: data model in place (#72-#74). Built in #12, #92.

## Purpose
Courses and public listing: course and cohort data shown on public pages, pricing in EGP/USD, publishing.

## Features
- `models.py`: `Course` (bilingual title, summary and description; kind live/workshop/recorded (see `docs/glossary.md`); status; prices in EGP and USD minor units).

- `series.py`: series of courses (#323): rules, publishing, and what other modules read.
- `young.py`: courses for ages 9 to 17, Edurima NextGen (#370): their profile and curriculum.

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

## Courses for ages 9 to 17 (#370)
- `course_young_profiles`: subject (`programming`, `ai`), both ages (9 to 17, included), whether the secondary school track lists it, place in the list, what is needed before and what the student builds. `course_units`: the curriculum, in order. Any course can have units; only young ones need them.
- A course is young exactly while it has a profile; `courses.audience` says the same, so lists can filter without a join. The adults' catalog (`published_course_ids`, `list_published`) never returns young courses.
- Moving a course into or out of the section makes it a draft, and is refused once it has groups (`has_cohorts`), so a student never ends up in a course for another age. A course in a series can't move (`course_in_series`), and a series takes adults' courses only (`young_course`).
- Publishing a young course needs at least one unit (`missing_units`).
- Endpoints are in `cohorts/young_router.py`, because the pages show open groups: `GET /catalog/young-courses`, `/catalog/young-courses/{slug}`, `GET/PUT/DELETE /admin/courses/{id}/young`, `PUT /admin/courses/{id}/units`. Changes are in the audit log as `course.update`, with unit titles only.
- Recorded courses (#403): a young course can be `recorded`. Its page shows the lessons instead of groups, and it is on sale once it has a lesson and a price in both currencies (`learning.lessons.get_course_on_sale`). It doesn't depend on the web app's `recordedCourses` switch, which is for adults' courses.
- `POST /admin/courses/{id}/recorded-copy` (`copies.py`) makes the recorded version of any live course: a draft with the same texts, prices, age profile and curriculum, at `{slug}-recorded`. It works once per course (`copy_exists`). The admin then adds lessons, for example from a live group's recordings.
- First courses (#372): `python -m edurima.nextgen` creates eight drafts with full curricula from `edurima/nextgen_content.py`, without a price. It skips every address that exists, so it never undoes the owner's changes.
