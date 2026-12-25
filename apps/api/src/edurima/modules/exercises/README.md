# exercises

Short sets of questions that the platform marks (#376). They belong to any course: recorded, live, or Edurima NextGen.

## What it does
- Five kinds of question: choose one, choose every right option, put lines in order, write a number, write a short answer. `marking.py` marks them; digits, capital letters and extra spaces don't matter in written answers.
- An exercise opens with a lesson (recorded), with a lecture number in each group (live), or at once. If that lecture is cancelled, the next one opens it. A class of an organisation that has no group of ours has no lectures to wait for, so all of them are open (#383).
- A student has a number of tries. After each one they see which questions are right. The right answers and explanations come only when nothing is left to try: all right, or the last try.
- The admin writes exercises, publishes them and reads results. Once a student has tried one it can be hidden, not deleted.

## The rule that matters
Right answers never reach the browser before the last try. `GET /exercises/{id}` leaves `accepted` and the explanations empty until then. Options have random ids, and lines to order are sorted by those ids, so the order they arrive in says nothing.

## Endpoints
- Student: `GET /me/exercises`, `GET /exercises/{id}`, `POST /exercises/{id}/attempts`. Another course's exercise answers 404; one that isn't open yet 409 `exercise_closed`; no tries left 409 `no_tries_left`.
- Instructor (#405, `instructor_router.py`): `GET /instructor/groups`, `/instructor/groups/{id}` and `/instructor/groups/{id}/exercises/{exercise_id}`. Only groups the instructor is assigned to, and only the students in them now; anything else is a 404. Names of students aged 9 to 17 are short, as in the live room. The numbers come from `results.py`, shared with the admin's page.
- Admin: `GET/POST /admin/courses/{id}/exercises`, `PUT/DELETE /admin/exercises/{id}`, `GET /admin/exercises/{id}/results`. Changes are in the audit log.

## Data
- `exercises`, `exercise_questions`: an edit replaces the questions; tries already sent stay as they were marked.
- `exercise_attempts`: every try with its answers. Exported and deleted with the account (`privacy.py`).
- `edurima.nextgen` adds a first exercise, as a draft, to each NextGen course without one (`nextgen_exercises.py`).

## Connections
Depends on `core`, `auth`, `catalog` (titles), `cohorts` (lecture times), `learning` (who has which course, lesson dates) and `admin` (audit log).

## How to test
`uv run pytest tests/modules/test_exercises.py tests/test_nextgen_content.py` with `DATABASE_URL` pointing at a disposable database.
