# points

Points and a weekly board for students aged 9 to 17 (#377).

## What it does
- A student earns points for a live lecture (at least half of it), an exercise (when it ends, for the best try) and a recorded lesson. Defaults: 10, 10 and 5; the admin changes them for what is earned from then on.
- A board per age group (9 to 11, 12 to 14, 15 to 17) and week. The week starts on Saturday 00:00 in Cairo. It shows the first 10 places, then the student's own place if it is further down. Equal points share a place.
- Everyone on it has a nickname the platform makes from a word and a number. The student can ask for another one, but nobody types one, so it can't hold a real name.
- The student can leave the board. The guardian can switch it off, and only the guardian can undo that.

## Rules and where they live
| Rule | Where |
| --- | --- |
| Each thing counts once | unique key on `point_entries` (user, kind, source) |
| Adults earn nothing | `service.award` asks `family` for the age |
| One age group only | `GET /me/board` takes no group; `service.board` filters by today's age |
| No names for students | `BoardRowOut` has no name and no id |
| Stopped accounts disappear | `auth.managed.active_ids` |

`award` is called by `cohorts.attendance`, `learning.router` and `exercises.router`, in the same transaction as what was finished. A lesson can be marked as finished without watching it, so its default is the lowest.

## Endpoints
- Student: `GET/PUT /me/points`, `GET /me/board?week=this|last`. 404 for adults and while points are off.
- Guardian: `GET/PUT /family/children/{id}/points`.
- Admin: `GET/PUT /admin/points/settings` (audited), `GET /admin/points/board`.

## Data
`point_entries`, `point_profiles`, `point_settings`. The first two are exported and deleted with the account (`privacy.py`).

## How to test
`uv run pytest tests/modules/test_points.py` with `DATABASE_URL` pointing at a disposable database.
