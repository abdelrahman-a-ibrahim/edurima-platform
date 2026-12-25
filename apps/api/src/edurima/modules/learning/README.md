# `learning` module

> Status: enrollments and access checks (#74, #128), lessons of recorded courses with protected playback (#14), progress and attachments (#15).

## Purpose
Who may access what. An **enrollment** grants one user access to one cohort (live, phase 1) or one course (recorded, phase 2). Every access check (joining a session, watching a recording) asks this module.

## Features
- `models.py`: `Enrollment` (user, exactly one target cohort or course, status active/cancelled/refunded, source paid/manual/free, paying order).

- `lessons.py`: lessons of recorded courses: order, video, release date, weekly release, and `get_watchable`, the one place that decides who may watch. `get_streamable` adds the app-only rule for the video itself (#170).
- `progress.py`: a student's recorded courses, where they stopped in each lesson, and what is complete.
- `attachments_router.py`: files that come with a lesson.

## Public interface
- `service.py`: `has_cohort_access`, `has_course_access`, `list_user_*` (what somebody may open: their enrollments, and the classes of organisations whose agreement runs, #383), `owns_*`, `list_own_*` (their enrollments only; for selling), `grant_cohort_access`, `grant_course_access` (idempotent).
- `lessons.py`: `get_course_on_sale` (published, with at least one lesson).

## Connections
- Depends on: `edurima.core`, `organisations.access` (#383).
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

**App-only (#170).** A lesson, or its whole course, can be marked `app_only`. Its playlists and key then answer `403` with `reason: app_only` to every client except an admin's preview; its files and progress stay available. No client passes yet. The apps (#162, #167) must bring a proof the server can check, because any browser can copy a header or a user agent. Lessons made from an app-only live course are app-only too.

## Selling recorded courses (#30)
| Endpoint | Who | What |
| --- | --- | --- |
| `GET /catalog/recorded-courses`, `GET /catalog/recorded-courses/{slug}` | Everyone | Courses on sale; one course with its outline (titles, lengths, opening dates, no ids; `outline.py`, also used by the NextGen course page, #403) |
| `POST /admin/courses/{id}/lessons/from-cohort` | Admin | Turn a live group's recordings into lessons, in lecture order |

Adding a group's recordings can be repeated: lectures that are already in the course are skipped. The files are not copied. The transcoder reads the lecture's own file, so keep the recording until its video is ready.

## Progress and attachments (#15)
| Endpoint | Who | What |
| --- | --- | --- |
| `GET /me/courses`, `GET /me/courses/{id}` | The student | Courses with progress; one course with all its lessons |
| `PUT /lessons/{id}/progress` | Who may watch the lesson | Save the position, or mark complete / not complete |
| `GET /lessons/{id}/attachments`, `GET /attachments/{id}/download` | Who may watch the lesson | List files; a download address that works for minutes |
| `POST /admin/lessons/{id}/attachments/upload`, then `POST /admin/lessons/{id}/attachments` | Admin | Sign an upload, attach it |
| `DELETE /admin/attachments/{id}` | Admin | Remove a file |

- Watching 90% of a video completes the lesson. Watching it again never undoes that; only the button does.
- Attachments are limited to a list of file types, `ATTACHMENT_MAX_BYTES` each and 20 per lesson. They are stored and served as downloads, never as pages. Deleting a lesson deletes its files.

## Data
Personal data (#159): `privacy.py` exports the user's enrollments and progress for `GET /me/export`. Progress is deleted with the account. Enrollments stay after account deletion, linked only to the anonymised user.

`enrollments`: a CHECK constraint requires exactly one of `cohort_id` / `course_id`; partial unique indexes allow only one **active** enrollment per user per cohort and per course. A student an admin moved (#434) has the old row as `moved` and a new row in the new group with the same `order_id`; `bought_cohort_id` names the group of the order, so a refund (`end_enrollment`) closes the place they have now. All rows carry `tenant_id`.

`lessons`: course, position (unique per course, checked at commit so lessons can swap), titles, video, release date, app-only.

`lesson_progress`: one row per user and lesson. `lesson_attachments`: name, storage key and size.

## Configuration
- `ATTACHMENT_MAX_BYTES`: largest file attached to a lesson (100 MB).

## How to test
`uv run pytest tests/test_data_model.py tests/modules/test_lessons.py`

## Admin enrollments (#115)
`admin_router.py`: `GET /admin/cohorts/{id}/enrollments` (names and emails in one batched lookup) and `GET /admin/cohorts/{id}/enrollments.csv`: UTF-8 with BOM so Excel shows Arabic names, dates in the cohort's time zone, and cells starting with `= + - @` prefixed with `'` (CSV injection). Admin only.
