# `protection` module

> Status: done (#169). Waits for the apps (#162, #167) to report.

## Purpose
Follows up attempts to record paid videos. A web page can't notice a recorder, so only our mobile and desktop apps report here.

## Features
- An app reports a screenshot or a recording; the answer says what to tell the student: `warn`, or `review` once the team will look at the account.
- A report within a minute of the last one belongs to the same attempt, so an app can repeat it while a recording runs.
- 5 attempts in 30 days that nobody looked at put the account on the admin's list.
- "Reviewed" takes it off the list and is in the audit log. New attempts count from zero.
- Nothing is blocked automatically: a screenshot can be an accident, so a person decides.

A changed app can stay silent, so an empty list is not proof that nobody records.

## Public interface
| Endpoint | Who | What |
| --- | --- | --- |
| `POST /me/capture-events` | Logged in | Report an attempt by this account; people can only report themselves |
| `GET /admin/capture-reviews` | Admin | Accounts that await a review, the latest attempt first |
| `POST /admin/capture-reviews/{user_id}/done` | Admin | Reviewed; `404` when nothing was waiting |

The admin page is `/admin/protection`. It appears when the web app's `apps` feature is on.

## Connections
- Publishes and subscribes to: nothing.
- Depends on: `edurima.core`, `auth` (roles, names), `admin` (audit log).

## Data
`capture_events`: account, kind, platform, what was on the screen, `reviewed_at`, with `tenant_id` and row-level security. Personal data (#159): in the export, deleted with the account.

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `RETENTION_CAPTURE_DAYS` | `365` | Days to keep attempts |

The limits (`REVIEW_AFTER`, `WINDOW`) are constants in `service.py`.

## How to test
`uv run pytest tests/modules/test_protection.py` with `DATABASE_URL` pointing at a disposable database.
